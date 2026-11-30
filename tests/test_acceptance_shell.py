#!/usr/bin/env python3
"""
Tests d'acceptance avec scripts shell réels
Exécute les vrais scripts LFS/BLFS dans un environnement contrôlé
"""

import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import pytest


class TestRealShellScripts:
    """Tests des scripts shell réels"""

    @pytest.fixture
    def test_env(self, temp_dir):
        """Create test environment fixture"""
        return {
            'LFS': str(temp_dir / 'lfs'),
            'TEST_MODE': '1',
            'PATH': os.environ.get('PATH', ''),
            'HOME': str(temp_dir),
        }

    @pytest.fixture
    def test_env(self, temp_dir):
        """Create test environment"""
        return {
            'LFS': str(temp_dir / 'lfs'),
            'TEST_MODE': '1',
            'PATH': os.environ.get('PATH', ''),
            'HOME': str(temp_dir),
        }

    @pytest.fixture
    def test_env(self, temp_dir):
        """Créer un environnement de test pour les scripts shell"""
        env = {
            'LFS': str(temp_dir / 'lfs'),
            'TEST_MODE': '1',
            'PATH': os.environ.get('PATH', ''),
            'HOME': str(temp_dir),
        }

        # Créer la structure de répertoires
        (temp_dir / 'lfs').mkdir(exist_ok=True)
        (temp_dir / 'sources').mkdir(exist_ok=True)
        (temp_dir / 'scripts').mkdir(exist_ok=True)

        return env

    @pytest.fixture
    def mock_script(self, temp_dir):
        """Créer un script shell simple pour test"""
        script_path = temp_dir / "test_script.sh"
        script_path.write_text("""#!/bin/bash
echo "Script executed"
echo "LFS=$LFS"
echo "TEST_MODE=$TEST_MODE"
exit 0
""")
        script_path.chmod(0o755)
        return script_path

    def test_execute_shell_script(self, mock_script, test_env):
        """Exécution d'un script shell simple"""
        result = subprocess.run(
            [str(mock_script)],
            env=test_env,
            capture_output=True,
            text=True
        )

        assert result.returncode == 0
        assert "Script executed" in result.stdout
        assert test_env['LFS'] in result.stdout

    def test_script_error_handling(self, temp_dir, test_env):
        """Test gestion d'erreur dans un script"""
        error_script = temp_dir / "error_script.sh"
        error_script.write_text("""#!/bin/bash
echo "Starting..."
exit 1
""")
        error_script.chmod(0o755)

        result = subprocess.run(
            [str(error_script)],
            env=test_env,
            capture_output=True,
            text=True
        )

        assert result.returncode == 1

    # tests/test_acceptance_shell.py - ligne 90
    def test_script_with_timeout(self, temp_dir, test_env):
        """Test script avec timeout"""
        timeout_script = temp_dir / "timeout_script.sh"
        timeout_script.write_text("""#!/bin/bash
    sleep 30
    echo "Done"
    """)
        timeout_script.chmod(0o755)

        start_time = time.time()
        try:
            result = subprocess.run(
                [str(timeout_script)],
                env=test_env,
                capture_output=True,
                text=True,
                timeout=2
            )
            elapsed = time.time() - start_time
            # Si le script termine avant timeout, c'est une erreur
            assert False, "Le script aurait dû timeout"
        except subprocess.TimeoutExpired:
            elapsed = time.time() - start_time
            assert elapsed < 5  # Doit timeout rapidement
            print(f"✅ Script correctement arrêté après {elapsed:.1f}s")

    def test_lfs_init_script_validation(self, temp_dir, test_env):
        """Validation de la syntaxe des scripts LFS"""
        lfs_scripts = [
            'lfs/05a-build-lfs-basic.sh',
            'lfs/05b-build-lfs-system.sh',
            'lfs/06a-init-system.sh',
            'lfs/06b-service-management.sh',
        ]

        for script_path in lfs_scripts:
            if Path(script_path).exists():
                # Vérifier la syntaxe bash (sans exécuter)
                result = subprocess.run(
                    ['bash', '-n', script_path],
                    capture_output=True,
                    text=True
                )
                assert result.returncode == 0, f"Syntax error in {script_path}"
                print(f"✅ Syntaxe valide: {script_path}")

    def test_blfs_desktop_script_validation(self, temp_dir, test_env):
        """Validation des scripts BLFS desktop"""
        blfs_scripts = [
            'blfs/09-build-desktop.sh',
            'blfs/10-build-applications.sh',
            'blfs/11-configure-desktop.sh',
        ]

        for script_path in blfs_scripts:
            if Path(script_path).exists():
                result = subprocess.run(
                    ['bash', '-n', script_path],
                    capture_output=True,
                    text=True
                )
                assert result.returncode == 0, f"Syntax error in {script_path}"
                print(f"✅ Syntaxe valide: {script_path}")

    def test_toolchain_script_exports_lfs_tools_path(self):
        """Toolchain script must use cross tools from $LFS/tools/bin."""
        toolchain_script = Path('host/04-build-toolchain.sh')
        assert toolchain_script.exists()
        content = toolchain_script.read_text()
        assert 'KERNEL_TYPE=${KERNEL_TYPE:-linux}' in content
        assert 'PATH="$LFS/tools/bin:/usr/bin:/bin"' in content
        assert "export LFS LFS_TGT LC_ALL=POSIX PATH" in content
        assert "export LFS LC_ALL LFS_TGT PATH" in content
        assert "find . -maxdepth 1 -type f -printf '%f\\n' | grep -E \"^${KERNEL_TYPE}-[0-9].*\\\\.tar\\\\.xz$\" | head -n1" in content
        assert 'LINUX_DIR=$(tar -tf "$LINUX_TAR" | head -1 | cut -d/ -f1)' in content

    def test_toolchain_temporary_tools_follow_lfs_book(self):
        """Toolchain script must build the Chapter 6 temporary tools exactly
        like the LFS book (cross configure with --host=$LFS_TGT, no autoconf
        cache files) and keep Binutils/GCC pass 2 before the tools loop.

        Regression test for the nightly toolchain failure: libstdc++ built
        with --prefix=$LFS/tools landed in a directory the pass 1 cross
        compiler does not search ('C++ compiler cannot create executables'
        in the GCC pass 2 libcody subconfigure).
        """
        toolchain_script = Path('host/04-build-toolchain.sh')
        assert toolchain_script.exists()
        content = toolchain_script.read_text()

        # The old gnulib cache hacks are gone: the book does not use them.
        assert 'CROSS_CACHE_TMPL' not in content, \
            "Cross-compile cache template must be removed (not in the LFS book)"
        assert '--cache-file=' not in content, \
            "Configure cache files must not be used (not in the LFS book)"

        # LFS 12.4 section 5.6: libstdc++ installs into the final location
        # through DESTDIR so the pass 1 cross compiler finds it via sysroot.
        assert '--prefix=/usr' in content
        assert 'make DESTDIR="$LFS" install' in content
        assert '--with-gxx-include-dir=/tools/"$LFS_TGT"/include/c++/' in content

        # LFS 12.4 section 6.18: GCC pass 2 needs LDFLAGS_FOR_TARGET and the
        # generic cc symlink.
        assert 'LDFLAGS_FOR_TARGET=-L"$PWD"/"$LFS_TGT"/libgcc' in content
        assert 'ln -sv gcc "$LFS/usr/bin/cc"' in content

        # The Chapter 6 loop must build every tool required by 05a.
        tools_loop = 'for pkg in m4 ncurses bash coreutils diffutils file ' \
            'findutils gawk grep gzip make patch sed tar xz bison bzip2; do'
        assert tools_loop in content, "Tool loop does not follow book order"

        # Book-mandated per-package handling must be present.
        assert 'gl_cv_func_strcasecmp_works=y' in content, \
            "Missing diffutils strcasecmp cross-compile answer (LFS 6.6)"
        assert 'make TIC_PATH="$(pwd)/build/progs/tic" install' in content, \
            "Missing native tic handling for ncurses (LFS 6.3)"
        assert 'FILE_COMPILE="$(pwd)/build/src/file"' in content, \
            "Missing native file binary handling (LFS 6.7)"
        assert 'ln -sv bash "$LFS/tools/bin/sh"' in content, \
            "Missing /tools/bin/sh symlink (LFS 6.4)"

        # Ordering: libstdc++ -> Binutils pass 2 -> GCC pass 2 -> tools loop.
        libstdc_pos = content.find('Building libstdc++')
        binutils_p2_pos = content.find('Building Binutils (pass 2)')
        gcc_p2_pos = content.find('Building GCC (pass 2)')
        tools_loop_pos = content.find('Building temporary tools (LFS Chapter 6)')
        assert -1 not in (libstdc_pos, binutils_p2_pos, gcc_p2_pos,
                          tools_loop_pos), "Missing toolchain stage marker"
        assert libstdc_pos < binutils_p2_pos < gcc_p2_pos < tools_loop_pos, \
            "Pass 2 stages must run after libstdc++ and before the tools loop"

    def test_shellcheck_on_scripts(self):
        """Exécuter shellcheck sur tous les scripts (si installé)"""
        try:
            subprocess.run(['shellcheck', '--version'], capture_output=True, check=True)
            shellcheck_available = True
        except (subprocess.CalledProcessError, FileNotFoundError):
            shellcheck_available = False
            pytest.skip("shellcheck not installed")

        scripts = list(Path('.').rglob('*.sh'))
        scripts = [s for s in scripts if 'venv' not in str(s) and '.pytest' not in str(s)]

        errors = []
        for script in scripts[:10]:  # Limiter pour le test
            result = subprocess.run(
                ['shellcheck', str(script)],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                errors.append(f"{script}: {result.stderr[:100]}")

        if errors:
            print(f"⚠️ Problèmes shellcheck détectés:\n" + "\n".join(errors[:5]))
        else:
            print(f"✅ shellcheck: {len(scripts)} scripts vérifiés")


class TestChrootEnvironment:
    """Tests pour l'environnement chroot (simulation)"""

    def test_chroot_simulation(self, temp_dir, test_env):
        """Simuler un environnement chroot"""
        chroot_dir = temp_dir / 'chroot'
        chroot_dir.mkdir()

        # Créer une structure minimale
        (chroot_dir / 'bin').mkdir()
        (chroot_dir / 'lib').mkdir()
        (chroot_dir / 'usr').mkdir()

        # Copier bash
        bash_path = shutil.which('bash')
        if bash_path:
            shutil.copy(bash_path, chroot_dir / 'bin/')

        test_env['CHROOT_TEST'] = '1'

        print(f"✅ Environnement chroot simulé créé: {chroot_dir}")

    def test_build_script_in_chroot(self, temp_dir, test_env):
        """Exécuter un script dans un chroot simulé"""
        chroot_dir = temp_dir / 'chroot'
        chroot_dir.mkdir()

        # Créer un script dans le chroot
        script_in_chroot = chroot_dir / 'test.sh'
        script_in_chroot.write_text("""#!/bin/sh
echo "Running inside chroot"
exit 0
""")
        script_in_chroot.chmod(0o755)

        # Copier les binaires nécessaires
        for cmd in ['sh', 'echo']:
            src = shutil.which(cmd)
            if src:
                dest = chroot_dir / 'bin' / cmd
                dest.parent.mkdir(exist_ok=True)
                shutil.copy(src, dest)

        # Exécution réelle (nécessite sudo pour chroot).
        #
        # On sonde d'abord, sans jamais laisser sudo demander un mot de
        # passe : sans -n il lit sur /dev/tty, et un pytest lance dans un
        # groupe de processus en arriere-plan y recoit SIGTTIN -- sudo et
        # pytest basculent alors en etat T, le timeout=5 ne se declenche
        # jamais et la suite entiere se fige (mesure sur cet arbre : un run
        # complet est reste gele 267 s sur `sudo chroot /tmp/.../test.sh`).
        # Le PermissionError d'avant etait du code mort : il n'arrive que si
        # Python ne parvient pas a lancer sudo, jamais quand sudo refuse.
        probe = subprocess.run(
            ['sudo', '-n', 'true'],
            capture_output=True,
            text=True,
            timeout=10
        )
        if probe.returncode != 0:
            pytest.skip("passwordless sudo unavailable; chroot needs real root")

        try:
            result = subprocess.run(
                ['sudo', '-n', 'chroot', str(chroot_dir), '/test.sh'],
                capture_output=True,
                text=True,
                timeout=5
            )
            print(f"Résultat chroot: {result.stdout}")
        except subprocess.TimeoutExpired:
            print("⚠️ Timeout dans chroot")


class TestIntegrationWorkflow:
    """Test du workflow complet (simulation)"""

    def test_complete_build_workflow_simulation(self, temp_dir):
        """Simulation du workflow de build complet"""
        from builder import LFSBuilder
        import json

        # Créer un fichier de config valide
        config_dir = temp_dir / 'config'
        config_dir.mkdir()
        config_file = config_dir / 'build.conf'
        config_file.write_text('{"lfs_version": "13.0"}')  # JSON valide

        output_dir = temp_dir / 'test_build'

        # Utiliser le fichier de config créé
        builder = LFSBuilder(
            profile='minimal',
            output_dir=output_dir,
            config_file=config_file  # Utiliser le fichier valide
        )

        # Vérifier l'environnement (sans exécuter)
        env = builder._get_env()
        assert 'LFS' in env
        assert 'PROFILE' in env
        assert env['PROFILE'] == 'minimal'

        # Vérifier la structure des stages
        stages = builder.get_build_stages()
        assert len(stages) > 10
        print(f"✅ {len(stages)} stages de build")

        # Vérifier les noms des stages critiques
        critical_stages = ['lfs-system', 'init-system']
        for stage in critical_stages:
            stage_names = [s[0] for s in stages]
            assert stage in stage_names, f"{stage} not found"
        print("✅ Tous les stages critiques présents")

    def test_real_script_execution_dry_run(self, temp_dir):
        """Exécution à sec des scripts réels (bash -n)"""
        scripts = []
        for pattern in ['lfs/*.sh', 'blfs/*.sh', 'host/*.sh', 'final/*.sh']:
            scripts.extend(Path('.').glob(pattern))

        scripts = [s for s in scripts if not s.name.startswith('_')]

        failed = []
        for script in scripts:
            result = subprocess.run(
                ['bash', '-n', str(script)],
                capture_output=True,
                text=True
            )
            if result.returncode != 0:
                failed.append((script, result.stderr))

        if failed:
            print(f"⚠️ {len(failed)} scripts avec erreurs de syntaxe:")
            for script, error in failed[:5]:
                print(f"  - {script}: {error[:100]}")
        else:
            print(f"✅ {len(scripts)} scripts syntaxiquement valides")


class TestLFSComplianceGuardrails:
    """Guardrail tests from docs/LFS_COMPLIANCE_AUDIT.md phase 6.

    These tests freeze the book-compliance fixes: no host binary
    imports in the LFS stages, a complete chapter 8 package list,
    per-package BLFS commands without error masking, and the
    standalone-system checks in final/16.
    """

    def test_lfs_scripts_have_no_host_binary_imports(self):
        """No stage may copy host binaries into the built system."""
        import re

        scripts = list(Path('lfs').glob('*.sh'))
        assert scripts, "lfs/ stage scripts not found"

        forbidden = ['copy_binaries', 'copy_host_binaries',
                     'import_host_binaries']
        # Host import pattern: cp from the host /bin or /usr/bin into the
        # $LFS tree.  In-chroot copies (no $LFS on the line) are fine.
        host_copy_re = re.compile(
            r'cp[^\n]*\s/(?:usr/)?bin/[^\n]*\$LFS')

        for script in scripts:
            content = script.read_text()
            for token in forbidden:
                assert token not in content, \
                    f"{script} still imports host binaries ({token})"
            assert not host_copy_re.search(content), \
                f"{script} copies binaries from the host /bin or /usr/bin"

    def test_chapter8_package_list_is_complete(self):
        """The chapter 8 loop must build every book package."""
        import re

        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        match = re.search(r'CH8_PACKAGES="([^"]*)"', content)
        assert match, "CH8_PACKAGES list not found in 05b"
        packages = set(match.group(1).split())

        # Critical LFS 12.4 chapter 8 packages (subset used as canary).
        expected = {
            'man-pages', 'iana-etc', 'glibc', 'zlib', 'bzip2', 'xz',
            'file', 'readline', 'm4', 'bc', 'flex', 'tcl', 'dejagnu',
            'pkgconf', 'binutils', 'gmp', 'mpfr', 'mpc', 'attr', 'acl',
            'libcap', 'libxcrypt', 'shadow', 'gcc', 'ncurses', 'sed',
            'psmisc', 'gettext', 'bison', 'grep', 'bash', 'libtool',
            'gdbm', 'gperf', 'expat', 'inetutils', 'less', 'perl',
            'autoconf', 'automake', 'openssl', 'libelf', 'libffi',
            'python', 'ninja', 'meson', 'kmod', 'coreutils',
            'diffutils', 'gawk', 'findutils', 'groff', 'grub', 'gzip',
            'iproute2', 'kbd', 'libpipeline', 'make', 'patch', 'tar',
            'texinfo', 'vim', 'udev', 'man-db', 'procps-ng',
            'util-linux', 'e2fsprogs', 'sysklogd', 'sysvinit',
        }
        missing = expected - packages
        assert not missing, f"Chapter 8 packages missing: {sorted(missing)}"

    def test_readline_configure_sees_tools_lib(self):
        """readline must link against the temporary ncursesw.

        Nightly #165 died in the chapter 8 readline build with
        "cannot find -lncursesw": the only ncursesw available at that
        point is the chapter 7 one in /tools/lib, which is outside the
        native compiler's default search paths, so the forced
        SHLIB_LIBS had nothing to resolve to.  configure must be given
        -L/tools/lib, and it must appear before the make that forces
        SHLIB_LIBS.
        """
        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        readline_pos = content.find('readline)')
        ldflags_pos = content.find('LDFLAGS="-L/tools/lib"', readline_pos)
        shlib_pos = content.find('SHLIB_LIBS="-lncursesw"', readline_pos)
        assert readline_pos != -1
        assert ldflags_pos > readline_pos, \
            "readline configure must expose /tools/lib to the linker"
        assert readline_pos < ldflags_pos < shlib_pos, \
            "-L/tools/lib must reach configure before make links shlibs"

    def test_blfs_base_uses_per_package_commands(self):
        """blfs-base must use the BLFS book commands, not a generic
        configure/make template, and must not mask build failures."""
        content = Path('blfs/08-build-blfs-base.sh').read_text()

        # The generic template is gone.
        assert 'compile_package' not in content, \
            "Generic compile_package template must be removed"

        # Per-package book commands.
        assert './config --prefix=/usr' in content, \
            "OpenSSL must be built with ./config (BLFS book)"
        assert '--openssldir=/etc/ssl' in content
        assert '--with-openssl' in content, "cURL must link against OpenSSL"
        assert '--with-ca-path=/etc/ssl/certs' in content

        # curl 8.15 requires libpsl, which needs libidn2 and
        # libunistring; the whole chain must be built before cURL in
        # this stage (08a runs later, nightly #178).
        for pkg in ('libunistring', 'libidn2', 'libpsl'):
            pkg_pos = content.find(f'find_archive {pkg})')
            curl_pos = content.find('find_archive curl)')
            assert pkg_pos != -1, f"{pkg} must be built in blfs-base"
            assert pkg_pos < curl_pos, \
                f"{pkg} must be installed before cURL (nightly #178)"
        assert 'meson setup --prefix=/usr' in content, \
            "libpsl uses the book meson build"
        assert '--buildtype=release' in content
        assert 'doc/libpsl' not in content, \
            "libpsl tarball ships no docs; book installs none (#179)"
        assert '--with-history' in content, "libxml2 needs readline history"
        assert 'PYTHON=/usr/bin/python3' in content

        # No error masking on package builds: '|| true' is only allowed
        # on mount/umount cleanup lines.
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith('#'):
                continue
            if '|| true' in stripped:
                assert 'mount' in stripped, \
                    f"Error masking outside mount cleanup: {stripped}"

    def test_blfs_base_refreshes_ld_cache_before_curl(self):
        """blfs-base must refresh the loader cache before curl configures.

        Nightly #223 (arm64/aarch64/sysvinit) ran 1h45m and then died in
        blfs-base at curl's configure: "checking run-time libs
        availability... failed / one or more libs available at link-time
        are not available run-time (-lidn2 -lpsl -lssl -lcrypto -lzstd
        -lz)".  Every one of those libraries installs under /usr/lib, but
        the chroot's /etc/ld.so.cache is the stale one left by the LFS
        chapter-8 build, so the aarch64 loader never resolves the
        openssl/IDN/psl stack installed moments earlier.  The stage must
        run ldconfig before curl, and pin the three BLFS libs to /usr/lib
        so none can split into /usr/lib64 (the libffi multi-os trap).
        """
        content = Path('blfs/08-build-blfs-base.sh').read_text()

        ldconfig_pos = content.find('/sbin/ldconfig')
        curl_pos = content.find('find_archive curl)')
        assert ldconfig_pos != -1, \
            "blfs-base must run ldconfig (nightly #223 curl run-time probe)"
        assert curl_pos != -1, "curl build missing from blfs-base"
        assert ldconfig_pos < curl_pos, \
            "ldconfig must run before curl is configured (nightly #223)"

        # The three BLFS libs curl links against must be pinned to /usr/lib
        # so the gcc multi-os directory cannot divert them to /usr/lib64.
        assert content.count('--libdir=/usr/lib') >= 2, \
            "libunistring and libidn2 must pin --libdir=/usr/lib (#223)"
        assert '--libdir=lib' in content, \
            "libpsl meson build must pin --libdir=lib (nightly #223)"

    def test_blfs_bootscripts_no_bulk_install(self):
        """blfs-bootscripts must never run a bulk make install.

        The BLFS book (introduction/bootscripts.html) installs each
        init script with its own "make install-<init-script>" target;
        the package Makefile defines no "install" rule, so the blanket
        "make install" added by the bootscripts installation feature
        aborted blfs-base with "No rule to make target 'install'"
        (nightly #181). blfs-base may only keep the source tree
        available for the per-service stages.
        """
        content = Path('blfs/08-build-blfs-base.sh').read_text()
        pos = content.find('---- blfs-bootscripts')
        assert pos != -1, "blfs-bootscripts section missing from blfs-base"
        for line in content[pos:].splitlines():
            assert line.strip() != 'make install', \
                "blfs-bootscripts has no bulk install target (nightly #181)"

    def test_blfs_libs_pcre2_not_a_prerequisite_and_precedes_glib2(self):
        """pcre2 is built by blfs-libs itself, never by an LFS stage.

        Nightly #183 (full/sysvinit/x86_64) died in blfs-libs after
        0.2 s with "Missing LFS prerequisites: pcre2": the
        verify_prerequisites check demanded a package no earlier
        stage installs, and the stage's own pcre2 build ran in the
        last phase, after glib2 (which hard-requires pcre2).  pcre2
        must stay out of the prerequisite list and run before glib2.
        """
        content = Path('blfs/08a-build-blfs-libs.sh').read_text()

        # The prerequisite loop must not mention pcre2.
        func_pos = content.find('verify_prerequisites()')
        assert func_pos != -1
        func_end = content.find('verify_prerequisites\n', func_pos)
        func = content[func_pos:func_end if func_end != -1 else
                       func_pos + 800]
        assert 'pcre2' not in func, \
            "pcre2 is provided by this stage, not by LFS (nightly #183)"

        # First pcre2 build must precede the glib2 build.
        pcre2_pos = content.find('run_build required pcre2')
        glib2_pos = content.find('run_build required glib2')
        assert pcre2_pos != -1, "pcre2 build missing from blfs-libs"
        assert glib2_pos != -1, "glib2 build missing from blfs-libs"
        assert pcre2_pos < glib2_pos, \
            "pcre2 must be built before glib2 (nightly #183)"

    def test_blfs_libs_builds_shared_mime_info_before_gdk_pixbuf(self):
        """shared-mime-info must precede gdk-pixbuf in blfs-libs.

        Nightly #191/#192 (all desktop profiles) died at gdk-pixbuf:
        since gdk-pixbuf 2.43 its meson build declares a hard
        dependency on the shared-mime-info pkg-config file
        ("Dependency \"shared-mime-info\" not found, tried pkgconfig
        and cmake"), but the stage built shared-mime-info after it.
        shared-mime-info itself only needs glib2 and libxml2, both
        already installed at that point, so the swap is safe.
        """
        content = Path('blfs/08a-build-blfs-libs.sh').read_text()
        smi_pos = content.find('run_build required shared-mime-info')
        pixbuf_pos = content.find('run_build required gdk-pixbuf')
        assert smi_pos != -1, \
            "shared-mime-info build missing from blfs-libs"
        assert pixbuf_pos != -1, "gdk-pixbuf build missing from blfs-libs"
        assert smi_pos < pixbuf_pos, \
            "shared-mime-info must be built before gdk-pixbuf " \
            "(nightly #191/#192)"

    def test_gdk_pixbuf_pinned_to_blfs_book_version(self):
        """gdk-pixbuf must stay at the BLFS 12.4 book version (2.42.x).

        Nightly #193 (all desktop profiles) died at gdk-pixbuf 2.44.4:
        meson reported `Dependency "glycin-2" not found, tried pkgconfig
        and cmake`.  Version 2.44.x introduced a hard meson dependency
        on glycin-2, which is not in the BLFS book and has no buildable
        release tarball.  The custom-sources.list override must pin the
        book version 2.42.12, whose only required dependencies are
        glib2, libjpeg-turbo, libpng and shared-mime-info.
        """
        content = Path('packages/custom-sources.list').read_text()
        assert 'gdk-pixbuf/2.42/gdk-pixbuf-2.42.12.tar.xz' in content, \
            "gdk-pixbuf must be pinned to BLFS book version 2.42.12"
        assert 'gdk-pixbuf/2.44' not in content, \
            "gdk-pixbuf 2.44.x requires glycin-2 (not in BLFS book)"

    def test_gdk_pixbuf_disables_internal_test_suite(self):
        """gdk-pixbuf must build with -D tests=false.

        Nightly #44 died while building gdk-pixbuf's own test suite for
        every profile that builds blfs-libs (xfce, gnome, kde, lxqt,
        full, java-dev, audio-studio and lg3d).  meson's 'tests' boolean
        defaults to true, so gen-resources.py runs the just-built
        gdk-pixbuf-pixdata over tests/icc-profile.png at compile time and
        aborts with "Couldn't recognize the image file format", which
        fails the stage at [99/277] Generating tests/resources.c.  meson
        gates the whole tests/ subdir on get_option('tests'), so
        -D tests=false skips the resource generation cleanly.  The BLFS
        book never builds or runs these internal tests and the shipped
        library is unaffected; this mirrors the fix Buildroot carries for
        the same failure.
        """
        content = Path('blfs/08a-build-blfs-libs.sh').read_text()
        start = content.index('build_commands_gdk_pixbuf()')
        end = content.index('build_commands_shared_mime_info()')
        fn = content[start:end]
        assert '-D tests=false' in fn, \
            "gdk-pixbuf must disable its internal test suite " \
            "(-D tests=false) so gen-resources.py never runs on " \
            "tests/icc-profile.png (nightly #44)"

    def test_libtirpc_gcc15_patch_in_custom_sources(self):
        """The libtirpc gcc15 patch must be in custom-sources.list.

        Nightly #193 (all CLI profiles) died at libtirpc 1.3.6:
        GCC 15 defaults to C23 where `()` means no-args, causing
        `conflicting types for 'xdr_opaque_auth'`.  The BLFS
        gcc15_fixes patch resolves this but is only fetched when
        listed in custom-sources.list.
        """
        content = Path('packages/custom-sources.list').read_text()
        assert 'libtirpc-1.3.6-gcc15_fixes' in content, \
            "libtirpc gcc15 patch missing from custom-sources.list"

    def test_prep_src_keeps_logs_off_stdout(self):
        """prep_src stdout is captured as the extracted directory.

        Nightly #184 (full/sysvinit/x86_64) died on the very first
        blfs-libs package: book_install ran
        pushd '[INFO] Building libpng from ...\\nlibpng-1.6.47'
        because prep_src logged to stdout, which book_install
        captures to obtain the directory name.  Every stage that
        defines prep_src must send its progress message to stderr.
        """
        for script in sorted(Path('blfs').glob('*.sh')):
            content = script.read_text()
            if 'prep_src()' not in content:
                continue
            if 'Building $pkg from $archive' not in content:
                continue
            assert 'log_info "Building $pkg from $archive" >&2' \
                in content, \
                f"{script}: prep_src log must go to stderr " \
                "(stdout is the directory name, nightly #184)"

    def test_kernel_stage_reads_sources_from_lfs_tree(self):
        """build-kernel must locate sources in $LFS/sources.

        Nightly #185 (minimal/sysvinit/x86_64) died with "Sources
        directory not found: /tmp/lfs-build/sources": the stage
        guessed $(dirname $LFS)/sources, but CI keeps the host
        downloads in build-release/sources.  The chroot mirror at
        $LFS/sources is populated by lfs-basic for every profile and
        is already asserted below for the native path, so it is the
        canonical location.
        """
        content = Path('lfs/08-build-kernel.sh').read_text()
        assert 'SOURCES_HOST="$LFS/sources"' in content
        assert '$(dirname "$LFS")/sources' not in content

    def test_blfs_base_builds_cmake_before_libs_stage(self):
        """blfs-base must install cmake before the 08a libs stage.

        Nightly #186 (full/sysvinit/x86_64) died on the second
        blfs-libs package: libjpeg-turbo ran cmake, which no stage
        ever built ("cmake: command not found").  The blfs-base
        stage now builds cmake with the book bootstrap commands;
        --no-system-* flags keep the bundled copy for every cmake
        dependency that does not exist yet at that point.
        """
        content = Path('blfs/08-build-blfs-base.sh').read_text()
        assert 'find_archive cmake' in content, \
            "blfs-base must build cmake (nightly #186)"
        assert './bootstrap --prefix=/usr' in content
        for lib in ('libarchive', 'libuv', 'nghttp2', 'zstd'):
            assert f'--no-system-{lib}' in content, \
                f"cmake must bundle {lib} (not built before 08a)"
        # cmake must land in blfs-base, before any expat/libxml2 work,
        # and no later stage may claim it is still missing.
        libs = Path('blfs/08a-build-blfs-libs.sh').read_text()
        assert 'cmake: command not found' not in libs

    def test_basic_networking_builds_libpcap_before_nmap(self):
        """Stage 23 must build system libpcap before nmap.

        Nightly #186 (minimal/x86_64/systemd) failed linking nmap:
        without a system libpcap, nmap statically compiles its
        bundled copy, which picks up the installed libnl-3 netlink
        support and leaves nl_*/genl_* symbols undefined at the
        final link.  The BLFS book lists libpcap as nmap's
        recommended dependency, so the stage builds it first.
        """
        content = Path('blfs/23-basic-networking.sh').read_text()
        pcap_pos = content.find('run_build required libpcap')
        nmap_pos = content.find('run_build required nmap')
        assert pcap_pos != -1, "libpcap build missing from stage 23"
        assert nmap_pos != -1, "nmap build missing from stage 23"
        assert pcap_pos < nmap_pos, \
            "libpcap must be built before nmap (nightly #186)"
        assert 'build_commands_libpcap' in content
        assert 'libpcap) have_pc libpcap ;;' in content

    def test_display_manager_builds_duktape_before_polkit(self):
        """Stage 08d must build duktape before polkit.

        polkit-126 defaults to the duktape JavaScript engine and the
        BLFS postlfs/polkit page lists "duktape-2.7.0 and GLib" as
        Required.  duktape ships in sources.list but no stage ever
        built it, so polkit's meson setup aborted the display-manager
        stage at "../meson.build:148:16: ERROR: C header 'duktape.h'
        not found" for all eight desktop profiles (Nightly #228).
        #227's session_tracking fix only let polkit get far enough to
        reach this header check.  The stage must build duktape with
        the general/duktape book commands and install it before
        polkit runs.
        """
        content = Path('blfs/08d-build-display-manager.sh').read_text()
        duktape_pos = content.find('run_build required duktape')
        polkit_pos = content.find('run_build required polkit')
        assert duktape_pos != -1, "duktape build missing from stage 08d"
        assert polkit_pos != -1, "polkit build missing from stage 08d"
        assert duktape_pos < polkit_pos, \
            "duktape must be built before polkit (nightly #228)"
        assert 'build_commands_duktape' in content
        assert 'duktape)' in content, \
            "is_installed must have a duktape case"
        assert '[ -f /usr/include/duktape.h ]' in content, \
            "is_installed must detect duktape by its installed header"
        # general/duktape builds the shared library, not the static
        # Makefile, and installs it under /usr so polkit finds
        # duktape.h and libduktape.so.
        assert 'make -f Makefile.sharedlibrary INSTALL_PREFIX=/usr' \
            in content

    def test_lg3d_stage_wires_both_init_systems(self):
        """The lg3d stage must wire a session for systemd AND sysvinit.

        The lg3d profile pins init_system=systemd, but the looking-glass.yml
        nightly overrides it to sysvinit via --init.  blfs/30-install-lg3d.sh
        therefore
        has to branch on INIT_SYSTEM: keep the systemd graphical.target unit
        and, on the sysvinit path, write the BLFS-style init.d launcher plus
        the runlevel-5 inittab respawn entry so the session actually starts at
        boot.  Without the sysvinit branch that leg installed /opt/lg3d but
        booted to a getty with no lg3d session.

        The lg3d profile now also enables a display manager, so both boot-graph
        legs are gated on DM_OWNS_DISPLAY: when LightDM owns :0 the standalone
        unit is left installed but NOT enabled and the inittab respawn is
        skipped, so the two never fight for :0.
        """
        content = Path('blfs/30-install-lg3d.sh').read_text()

        # The stage keys off the effective init system builder.py exports.
        assert 'INIT="${INIT_SYSTEM:-systemd}"' in content, \
            "lg3d stage must read INIT_SYSTEM to pick the session wiring"

        # systemd path is preserved.
        assert 'write_session_unit()' in content
        assert 'WantedBy=graphical.target' in content

        # sysvinit path: BLFS-style init.d launcher respawned from inittab.
        assert 'write_sysv_session()' in content
        assert '$LFS/etc/rc.d/init.d/lg3d' in content
        assert 'exec /usr/bin/xinit ${LG3D_RUN} -- /usr/bin/Xorg :0 vt1 ' \
            '-nolisten tcp' in content
        assert 'export JAVA_HOME=/opt/jdk-21' in content
        assert "echo 'lg3d:5:respawn:/etc/rc.d/init.d/lg3d'" in content
        assert "sed -i 's/^id:[0-9]*:initdefault:/id:5:initdefault:/'" \
            in content, "sysvinit leg must boot into runlevel 5"

        # Both artifacts flow through one dispatcher so Docker and native
        # paths stay init-aware.
        assert 'write_session()' in content
        assert content.count('write_session\n') >= 2, \
            "Docker and native paths must both call write_session"

        # Nightly #252: the session files land in root-owned directories
        # ($LFS/etc/systemd/system, $LFS/etc/rc.d/init.d) created by
        # run_privileged mkdir, but the build runs as the unprivileged lfs
        # user, so an unprivileged `cat >"$LFS/..."` redirect dies with
        # "Permission denied".  The heredocs must stream through
        # run_privileged tee instead.
        assert 'cat >"$LFS/' not in content, \
            "lg3d stage must not write into $LFS with an unprivileged " \
            "redirect; use run_privileged tee"
        assert content.count('run_privileged tee "$LFS/') >= 3, \
            "systemd unit, sysvinit launcher and install-lg3d.sh must all " \
            "be written via run_privileged tee"

        # DM-aware boot graph: the stage reads the profile's display_manager
        # flag and gates BOTH the systemd graphical.target enable and the
        # sysvinit inittab respawn on it, so LightDM is the only :0 client.
        assert 'DM_OWNS_DISPLAY=false' in content
        assert 'if [ "${LFS_PROFILE_DISPLAY_MANAGER:-false}" = "true" ]; then' \
            in content, \
            "lg3d stage must read the profile's display_manager flag"
        # The systemd enable sits in the DM-absent else branch.
        assert 'if [ "$DM_OWNS_DISPLAY" = "true" ]; then' in content
        assert 'installed but not enabled' in content
        # The inittab respawn is skipped (runlevel 5 still set) under a DM.
        assert 'display manager owns the session' in content

    def test_inkscape_overridden_via_conglomeration_mirror(self):
        """The dead inkscape.org gallery URL must be overridden.

        Nightly #186 reported HTTP 403 for
        inkscape.org/gallery/item/56344/inkscape-1.4.2.tar.xz: the
        gallery item URL expired.  custom-sources.list is the only
        file that overrides the fetched official wget-lists, so the
        BLFS conglomeration mirror must be listed there exactly
        once.
        """
        content = Path('packages/custom-sources.list').read_text()
        url = ('https://ftp2.osuosl.org/pub/blfs/conglomeration/'
               'inkscape/inkscape-1.4.2.tar.xz')
        assert content.count(url) == 1, \
            "inkscape conglomeration override missing or duplicated"
        assert 'inkscape.org/gallery' not in content

    def test_final_validation_has_standalone_guardrails(self):
        """final/16 must verify /tools removal and scan for /tools
        rpaths (audit finding F-08)."""
        content = Path('final/16-validate-build.sh').read_text()
        assert '/tools removed' in content
        assert 'readelf -d' in content
        assert 'RPATH|RUNPATH' in content
        assert 'config-' in content, \
            "Kernel .config provenance check missing"

    def test_ncurses_built_with_gnu17_for_gcc15(self):
        """ncurses must be built with -std=gnu17 under GCC 15.

        GCC 15 defaults to C23 where bool is a keyword; ncurses
        configure then misdetects bool and emits a curses.h that
        leaks "#define bool unsigned char" into the C++ binding,
        breaking it against GCC 15 libstdc++ headers. Regression
        test for the nightly toolchain failures.
        """
        for script in ('host/04-build-toolchain.sh',
                       'lfs/05b-build-lfs-system.sh'):
            content = Path(script).read_text()
            assert 'CFLAGS="-O2 -std=gnu17"' in content, \
                f"{script} must force C17 for ncurses (GCC 15 bool bug)"

    def test_toolchain_provides_shared_libgcc_for_temp_tools(self):
        """The temporary tools must link against a shared libgcc.

        The Chapter 6 tools link with the pass 1 cross compiler whose
        static-only libgcc keeps unwind symbols hidden since GCC 14, so
        the ncurses --with-cxx-shared demo link failed in the nightly
        with "hidden symbol _Unwind_GetLanguageSpecificData in libgcc.a
        referenced by DSO". GCC pass 2 runs before the tools loop and
        installs libgcc_s.so.1 into the sysroot; the stage must verify
        it exists and the temporary ncurses build must link -lgcc_s.
        """
        content = Path('host/04-build-toolchain.sh').read_text()

        # GCC pass 2 installs libgcc_s.so.1 before the tools loop and
        # the stage fails fast when it is missing.
        gcc_p2_pos = content.find('Building GCC (pass 2)')
        tools_loop_pos = content.find(
            'Building temporary tools (LFS Chapter 6)')
        libgcc_check_pos = content.find('$LFS/usr/lib/libgcc_s.so.1')
        assert -1 not in (gcc_p2_pos, tools_loop_pos, libgcc_check_pos)
        assert gcc_p2_pos < libgcc_check_pos < tools_loop_pos, \
            "libgcc_s.so.1 must be verified after GCC pass 2 and " \
            "before the tools loop"

        # Temporary ncurses resolves unwind symbols via the shared
        # libgcc instead of the hidden static ones.
        ncurses_pos = content.find('ncurses)')
        assert ncurses_pos != -1
        assert content.find('LDFLAGS="-lgcc_s ', ncurses_pos) > \
            ncurses_pos, "Temporary ncurses must link with -lgcc_s"

    def test_toolchain_normalizes_lib64_for_all_targets(self):
        """GCC must install 64-bit libraries into lib, not lib64,
        for every supported target.

        The nightly aarch64 build failed because GCC pass 2 installed
        libgcc_s.so.1 into $LFS/usr/lib64 (the MULTILIB_OSDIRNAMES
        default), tripping the libgcc_s fail-fast guard that looks in
        $LFS/usr/lib. The lib64 -> lib sed from LFS book section 5.3
        must therefore be keyed on the target triple (not uname -m,
        which differs on cross builds) and cover aarch64 in addition
        to x86_64, in the libstdc++ pass and both GCC passes.
        """
        content = Path('host/04-build-toolchain.sh').read_text()

        # libstdc++ plus GCC pass 1 and pass 2 all normalize aarch64.
        assert content.count('/mabi.lp64=/s/lib64/lib/') == 3, \
            "aarch64 lib64 -> lib sed missing from a GCC build step"
        assert 'gcc/config/aarch64/t-aarch64-linux' in content

        # Keyed on the target triple so cross builds are covered;
        # no target-layout decision may key on the host uname -m.
        assert content.count('case "$LFS_TGT" in') == 6
        assert 'case $(uname -m) in' not in content

    def test_temp_coreutils_uses_dummy_man_for_man_pages(self):
        """Temporary coreutils must not run the real help2man.

        When target binaries happen to execute on the build host
        (same architecture), autoconf resolves cross_compiling to
        "no" and coreutils runs help2man against them; the nightly
        x86_64 build then died on "help2man: can't get `--help' info
        from man/stty.td/stty". Forcing run_help2man=man/dummy-man
        selects the distributed man pages, exactly like a genuine
        cross build.
        """
        content = Path('host/04-build-toolchain.sh').read_text()
        coreutils_pos = content.find('coreutils)')
        assert coreutils_pos != -1
        assert content.find('run_help2man=man/dummy-man',
                            coreutils_pos) > coreutils_pos, \
            "Temporary coreutils must force dummy-man for man pages"
        assert 'make -j"$NUM_JOBS" $make_flags' in content

    def test_toolchain_cross_builds_keep_host_utils_first(self):
        """Cross builds must not let $LFS/tools/bin shadow host
        utilities.

        The nightly aarch64 run died in coreutils "make install" with
        mv "'_inst.451424_' ... are the same file" right after qemu
        reported "aarch64-binfmt-P: Could not open
        '/lib/ld-linux-aarch64.so.1'": with $LFS/tools/bin leading
        PATH, the install machinery resolved cp/mv/basename/... to
        freshly installed aarch64 binaries the host cannot execute.
        Native builds keep the book order; cross builds put the host
        directories first (the cross toolchain only exists in
        $LFS/tools/bin, so it still resolves) and export
        QEMU_LD_PREFIX so any binfmt-mediated execution of target
        binaries resolves the loader from the sysroot.
        """
        content = Path('host/04-build-toolchain.sh').read_text()
        assert 'PATH="$LFS/tools/bin:/usr/bin:/bin"' in content, \
            "Native builds must keep the book PATH order"
        assert 'PATH="/usr/bin:/bin:$LFS/tools/bin"' in content, \
            "Cross builds must put host directories first in PATH"
        assert 'export QEMU_LD_PREFIX="${QEMU_LD_PREFIX:-$LFS}"' \
            in content, "Cross builds must export QEMU_LD_PREFIX"
        # The PATH policy keys on the target triple, and the host-first
        # branch sits before the PATH export.
        case_pos = content.find('"$(uname -m)"*)')
        host_first_pos = content.find(
            'PATH="/usr/bin:/bin:$LFS/tools/bin"')
        export_pos = content.find(
            'export LFS LFS_TGT LC_ALL=POSIX PATH')
        assert -1 not in (case_pos, host_first_pos, export_pos)
        assert case_pos < host_first_pos < export_pos

    def test_temp_tools_carry_tools_lib_rpath(self):
        """Temporary tools must carry an rpath toward the tools lib dir.

        The nightly xfce lfs-system run died on the very first source
        extraction: tar invoked /tools/bin/xz, which failed with
        "error while loading shared libraries: liblzma.so.5". The
        temporary tools link against the target glibc whose loader
        only searches /lib and /usr/lib at runtime, so /tools/lib is
        invisible inside the chapter 7/8 chroot. Every temporary tools
        configure call must therefore pass an rpath LDFLAGS.

        The rpath must carry BOTH roots: $LFS/tools/lib (build host,
        where the tools live during the toolchain stage) and /tools/lib
        (the chroot, where $LFS is / and the same binaries run during
        lfs-system). Embedding only $LFS/tools/lib resolves to a
        non-existent path inside the chroot, which is exactly what made
        the earlier fix a no-op there.
        """
        content = Path('host/04-build-toolchain.sh').read_text()
        # Both the host-root and the chroot-root lib dirs are covered.
        assert 'tools_rpath="-Wl,-rpath,$LFS/tools/lib ' \
            '-Wl,-rpath,/tools/lib"' in content, \
            "rpath must cover both $LFS/tools/lib and /tools/lib"
        # Generic loop configure plus the file branch pass the rpath;
        # ncurses merges it into its own LDFLAGS.
        assert content.count('LDFLAGS="$tools_rpath"') == 2
        assert 'LDFLAGS="-lgcc_s $tools_rpath"' in content

    def test_uboot_uses_lfs_sources_not_host_root(self):
        """The uboot stage must build inside $LFS/sources, never a
        host-level /sources.

        The nightly arm64/aarch64 run passed the toolchain stage but
        died in the uboot stage with "mkdir: cannot create directory
        '/sources': Permission denied": the stage runs as the
        unprivileged lfs user, which cannot create /sources at the host
        root. The U-Boot sources must be downloaded into the builder's
        sources directory ($LFS/sources), which already exists and is
        owned by lfs.
        """
        content = Path('host/05-build-uboot.sh').read_text()
        # The stage works from $LFS/sources, not a host-level /sources.
        assert 'SOURCES_DIR="${LFS:-/mnt/lfs}/sources"' in content
        assert 'mkdir -p /sources' not in content, \
            "uboot must not create a host-level /sources directory"
        assert 'cd /sources' not in content, \
            "uboot must not cd into a host-level /sources directory"

    def test_uboot_maps_kernel_arch_to_uboot_arm(self):
        """Kernel-style arch names must map to U-Boot's ARCH=arm.

        Nightly #161 advanced past the $LFS/sources fix and died in
        the U-Boot build with "ln: failed to create symbolic link
        'arch/aarch64/include/asm/arch'": the builder exports the
        kernel architecture name (aarch64), but U-Boot has no
        arch/aarch64 or arch/arm64 tree — every 32/64-bit ARM board
        builds with ARCH=arm, selected by the defconfig.
        """
        content = Path('host/05-build-uboot.sh').read_text()
        assert 'aarch64*|arm64*)' in content, \
            "uboot must map kernel arch names to U-Boot arch names"
        case_pos = content.find('aarch64*|arm64*)')
        map_pos = content.find('ARCH=arm', case_pos)
        first_make = content.find('make ARCH="${ARCH}"')
        assert -1 not in (map_pos, first_make)
        assert case_pos < map_pos < first_make, \
            "ARCH must be normalized before the first make call"

    def test_bc_links_against_tools_lib_ncursesw(self):
        """bc must resolve readline's DT_NEEDED libncursesw.so.6.

        Nightly #167 (full/sysvinit/x86_64) died in lfs-system while
        linking bin/bc: the readline built just before bc links
        against chapter 7's ncurses (/tools/lib) and carries DT_NEEDED
        libncursesw.so.6, while the native ncurses is only built after
        gcc. bc's final link had no search path for /tools/lib, so ld
        reported "libncursesw.so.6 not found" and undefined tputs/
        tgoto references. bc's configure consumes LDFLAGS from the
        environment, so the fix mirrors the readline case's exposure.
        """
        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        bc_pos = content.find('    bc)\n')
        assert bc_pos != -1, "05b must keep a bc build case"
        bc_block = content[bc_pos:content.find(';;', bc_pos)]
        assert "LDFLAGS='-L/tools/lib -Wl,-rpath-link,/tools/lib'" \
            in bc_block, \
            "bc must expose /tools/lib so ld resolves libncursesw.so.6"
        readline_pos = content.find('    readline)\n')
        assert readline_pos != -1 and readline_pos < bc_pos, \
            "bc builds after readline and consumes its shared lib"

    def test_gcc_cc_link_tolerates_existing_target(self):
        """The gcc cc symlink must not fail when gcc installs it.

        Nightly #168 (minimal and java-dev, sysvinit/x86_64) died in
        lfs-system immediately after gcc's make install with "ln:
        failed to create symbolic link '/usr/bin/cc': File exists":
        GCC >= 15 creates /usr/bin/cc during make install itself, so
        the book's legacy `ln -sv gcc /usr/bin/cc` aborts the stage
        under set -e. The link creation must be guarded so re-runs and
        modern compilers both survive.
        """
        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        gcc_pos = content.find('    gcc)\n')
        assert gcc_pos != -1, "05b must keep a gcc build case"
        # The gcc case nests a `case $(uname -m)` with its own ;;, so
        # slice up to the next top-level package instead.
        end_pos = content.find('    ncurses)\n', gcc_pos)
        assert end_pos != -1
        gcc_block = content[gcc_pos:end_pos]
        assert '[ -e /usr/bin/cc ] || ln -sv gcc /usr/bin/cc' \
            in gcc_block, \
            "gcc's cc link must be skipped when gcc installed it"
        assert '\n        ln -sv gcc /usr/bin/cc\n' not in gcc_block, \
            "unguarded cc link would fail on GCC >= 15"

    def test_usr_bin_env_bridged_before_openssl(self):
        """/usr/bin/env must exist in the chroot before openssl.

        Nightly #169 (minimal/sysvinit/x86_64) died in lfs-system at
        openssl: "./config: /sources/openssl-3.5.2/Configure:
        /usr/bin/env: bad interpreter: No such file or directory".
        LFS 12.4 6.5 installs the temporary Coreutils under /usr, so
        env exists when chapter 8 starts; here the temporary tools
        live under /tools, so lfs-basic must bridge /usr/bin/env to
        /tools/bin/env and lfs-system must drop the bridge before the
        final Coreutils install (make install would write through the
        symlink into /tools, leaving a dangling /usr/bin/env once
        /tools is removed).
        """
        basic = Path('lfs/05a-build-lfs-basic.sh').read_text()
        assert 'ln -sfn /tools/bin/env "$LFS/usr/bin/env"' in basic, \
            "lfs-basic must bridge /usr/bin/env to the temporary env"
        assert '[ ! -e "$LFS/usr/bin/env" ]' in basic, \
            "the env bridge must not clobber an existing real env"

        system = Path('lfs/05b-build-lfs-system.sh').read_text()
        coreutils_pos = system.find('    coreutils)\n')
        assert coreutils_pos != -1, "05b must keep a coreutils case"
        block = system[coreutils_pos:system.find(';;', coreutils_pos)]
        drop_pos = block.find('rm -f /usr/bin/env')
        install_pos = block.find('\n        make install\n')
        assert drop_pos != -1 and install_pos != -1, \
            "coreutils must drop the env bridge before installing"
        assert drop_pos < install_pos, \
            "make install would write through the env bridge symlink"

    def test_meson_case_keeps_pip_console_script(self):
        """The meson case must not symlink /usr/bin/meson over itself.

        Nightly #170 (all profiles) died in lfs-system at kmod with
        "meson: command not found": pip had installed the real
        /usr/bin/meson console script, then the case ran
        `ln -sfv meson /usr/bin/meson`, replacing it with a relative
        self-referencing symlink. The BLFS book installs meson with
        pip3 only, no symlink.
        """
        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        meson_pos = content.find('    meson)\n')
        assert meson_pos != -1, "05b must keep a meson build case"
        block = content[meson_pos:content.find(';;', meson_pos)]
        assert 'pip3 wheel' in block and 'pip3 install' in block
        assert 'ln -sfv meson /usr/bin/meson' not in block, \
            "the self-link clobbers the pip-installed console script"
        assert 'command -v meson' in block, \
            "a missing meson must fail the meson case, not kmod/udev"

    def test_root_unsafe_packages_force_configure(self):
        """coreutils and tar must bypass the gnulib root check.

        Nightly #172 (xfce/sysvinit/x86_64) died in lfs-system at
        tar-1.35: "you should not run configure as root (set
        FORCE_UNSAFE_CONFIGURE=1 ...)". Chapter 8 builds run as root
        inside the chroot, and the book sets FORCE_UNSAFE_CONFIGURE=1
        for the packages whose configure performs the root check.
        """
        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        for pkg in ('coreutils', 'tar'):
            pos = content.find(f'    {pkg})\n')
            assert pos != -1, f"05b must keep a {pkg} build case"
            block = content[pos:content.find(';;', pos)]
            assert 'FORCE_UNSAFE_CONFIGURE=1' in block, \
                f"{pkg} configure rejects root without FORCE_UNSAFE_CONFIGURE"

    def test_initramfs_supports_live_squashfs(self):
        """The live ISO boots with root=/dev/sr0, but the real root is
        the live.squashfs stored on the media.

        Without mounting the squashfs, switch_root dies on the missing
        /sbin/init ("Attempted to kill init" panic) and neither a real
        live boot nor the QEMU smoke test can reach userspace.
        """
        content = Path('final/12-create-initramfs.sh').read_text()
        assert 'live.squashfs' in content
        # mount -o loop automatically sets up the loop device, avoiding the
        # need for /dev/loop0 to exist beforehand (devtmpfs may not create
        # it).  The squashfs is the read-only overlay *lower*; a writable
        # tmpfs upper is stacked on top so the live session has a root it
        # can write to (the 0.57.4 images mounted the squashfs directly on
        # /sysroot and every boot script failed on the first write).
        assert 'mount -o loop,ro /mnt/live.squashfs /live/lower' in content
        assert 'mount -t overlay overlay' in content
        assert 'switch_root /sysroot /sbin/init' in content

    def test_initramfs_unlocks_luks_and_lvm(self):
        """The initramfs must unlock a LUKS root and activate LVM before
        switch_root, or an encrypted install (blfs/22 offers
        enableLuksAutomatedPartitioning) drops to a shell at boot.

        final/12 bundles the dynamic cryptsetup/lvm binaries with every
        DT_NEEDED library they pull in, and the init script parses
        cryptdevice=/rd.luks.uuid= from /proc/cmdline, opens the container
        with `cryptsetup luksOpen`, then runs `lvm vgchange -ay --sysinit`
        so an LVM-on-LUKS root resolves.  dm-crypt is built into vmlinuz
        (config/kernel-config*), so nothing is modprobe'd here -- the
        busybox initramfs loads no modules at all.
        """
        content = Path('final/12-create-initramfs.sh').read_text()
        assert 'cryptdevice=' in content
        assert 'luksOpen' in content
        assert 'vgchange -ay --sysinit' in content
        # cryptsetup + lvm must be bundled with their shared libraries.
        assert 'bundle_tool' in content
        assert 'Bundling cryptsetup' in content
        assert 'Bundling lvm' in content

    def test_kernel_config_supports_live_boot_and_serial(self):
        """Live boot needs iso9660/squashfs/loop; the QEMU smoke test
        observes the guest through console=ttyS0."""
        content = Path('config/kernel-config').read_text()
        for option in ('CONFIG_ISO9660_FS=y', 'CONFIG_SQUASHFS=y',
                       'CONFIG_BLK_DEV_LOOP=y',
                       'CONFIG_SERIAL_8250=y',
                       'CONFIG_SERIAL_8250_CONSOLE=y'):
            assert option in content, f"kernel-config lacks {option}"

    def test_qemu_boot_smoke_script_is_a_real_gate(self):
        """The smoke test must reject panics and silent boots.

        Every regression since nightly #169 was caught during the
        build, never by booting the artifact; the reusable script is
        the post-build gate for nightly, release and iso-from-cache.
        """
        script = Path('tools/qemu-boot-smoke.sh')
        assert script.exists()
        content = script.read_text()
        assert 'set -euo pipefail' in content
        # Failure paths: kernel panic, silent boot, no userspace.
        assert 'Kernel panic' in content
        assert 'Linux version' in content
        # Direct kernel boot with a serial console, not the fragile
        # 90s -cdrom attempt whose -append flag was ignored.
        assert 'console=ttyS0' in content
        assert '-kernel "$WORKDIR/vmlinuz"' in content

    def test_kernel_configs_enumerate_boot_block_devices(self):
        """Every bootable kernel-config fragment must carry the block,
        initramfs and devtmpfs stack, or the built kernel cannot mount
        root.

        lfs/08-build-kernel.sh seeds .config from the fragment and runs
        `make olddefconfig`, which defaults every unnamed symbol to n.
        SCSI, BLK_DEV_SD, BLK_DEV_INITRD and DEVTMPFS all default to n,
        and CONFIG_ATA depends on SCSI -- so the pre-#224 fragments, which
        set only CONFIG_ATA/SATA_AHCI, had ATA silently dropped and could
        neither enumerate the QEMU q35 AHCI disk nor honour -initrd.  The
        boot smoke test then panicked with "VFS: Cannot open root device
        ... unknown-block(0,0): error -6" and an empty partition list for
        every headless profile (Nightly #224).

        PCI is the same trap one level down (Nightly #228/#229): the
        fragments named CONFIG_SATA_AHCI/ATA_PIIX/VIRTIO_PCI=y but never
        CONFIG_PCI, and SATA_AHCI depends on `ATA && PCI`, so olddefconfig
        resolved PCI to n and silently dropped the AHCI host driver.  The
        kernel then never bound the q35 ICH9 SATA controller, made no
        /dev/sda, and the initramfs dropped to a shell with "Root device
        not found" -- the boot smoke test failed for every x86_64 profile
        that reached it, and the #227 wait_for_dev poll could not help
        because built-in drivers probe before /init ever runs.
        """
        boot_stack = (
            'CONFIG_PCI=y',
            'CONFIG_SCSI=y',
            'CONFIG_BLK_DEV_SD=y',
            'CONFIG_BLK_DEV_INITRD=y',
            'CONFIG_RD_ZSTD=y',
            'CONFIG_DEVTMPFS=y',
            'CONFIG_EFI_PARTITION=y',
        )
        for name in ('kernel-config', 'kernel-config-audio-studio',
                     'kernel-config-arm64'):
            content = Path(f'config/{name}').read_text()
            for option in boot_stack:
                assert option in content, f"{name} lacks {option}"
            # CONFIG_ATA depends on SCSI: never enable ATA without SCSI,
            # or olddefconfig drops both and the SATA disk disappears.
            if 'CONFIG_ATA=y' in content:
                assert 'CONFIG_SCSI=y' in content, \
                    f"{name} enables ATA without its SCSI dependency"
            # CONFIG_SATA_AHCI depends on `ATA && PCI`: naming AHCI without
            # PCI lets olddefconfig drop the AHCI host driver, so the q35
            # ICH9 SATA disk is never bound and /dev/sda does not exist
            # (Nightly #228/#229).
            if 'CONFIG_SATA_AHCI=y' in content:
                assert 'CONFIG_PCI=y' in content, \
                    f"{name} enables SATA_AHCI without its PCI dependency"
                assert 'CONFIG_ATA=y' in content, \
                    f"{name} enables SATA_AHCI without its ATA dependency"

    def test_kernel_configs_carry_hardening_baseline(self):
        """Every kernel-config fragment must carry the Phase 1 hardening
        baseline: SELinux as the single active LSM, lockdown, signed and
        force-verified modules, the memory/allocation knobs, IMA/EVM, eBPF
        hardening and /dev/mem closed.

        lfs/08-build-kernel.sh seeds .config from the fragment then runs
        `make olddefconfig`, which resolves every unnamed security symbol to
        its (insecure) upstream default -- the same trap the boot-block test
        above documents -- so each option has to be named explicitly in all
        six variants.  AppArmor must be compiled OUT and absent from
        CONFIG_LSM to resolve the former dual-LSM (SELINUX + APPARMOR)
        conflict; SELinux is the single selected MAC.
        """
        baseline = (
            'CONFIG_SECURITY_SELINUX=y',
            '# CONFIG_SECURITY_APPARMOR is not set',
            'CONFIG_LSM="lockdown,yama,integrity,selinux"',
            'CONFIG_SECURITY_YAMA=y',
            'CONFIG_SECURITY_LOCKDOWN_LSM=y',
            'CONFIG_SECURITY_LOCKDOWN_LSM_EARLY=y',
            'CONFIG_LOCKDOWN_KERNEL_FORCE_INTEGRITY=y',
            'CONFIG_MODULE_SIG=y',
            'CONFIG_MODULE_SIG_FORCE=y',
            'CONFIG_MODULE_SIG_SHA512=y',
            'CONFIG_MODULE_SIG_KEY="certs/signing_key.pem"',
            'CONFIG_HARDENED_USERCOPY=y',
            'CONFIG_INIT_ON_ALLOC_DEFAULT_ON=y',
            'CONFIG_INIT_ON_FREE_DEFAULT_ON=y',
            'CONFIG_SLAB_FREELIST_RANDOMIZED=y',
            'CONFIG_SLAB_FREELIST_HARDENED=y',
            'CONFIG_STACKPROTECTOR_STRONG=y',
            'CONFIG_STRICT_KERNEL_RWX=y',
            'CONFIG_STRICT_MODULE_RWX=y',
            'CONFIG_RANDOMIZE_BASE=y',
            'CONFIG_IMA=y',
            'CONFIG_IMA_APPRAISE=y',
            'CONFIG_EVM=y',
            'CONFIG_BPF_JIT_ALWAYS_ON=y',
            'CONFIG_BPF_UNPRIV_DEFAULT_OFF=y',
            '# CONFIG_DEVMEM is not set',
        )
        variants = ('kernel-config', 'kernel-config-arm64',
                    'kernel-config-audio-studio', 'kernel-config-brax3',
                    'kernel-config-gnu-free', 'kernel-config-pinebook')
        for name in variants:
            content = Path(f'config/{name}').read_text()
            for option in baseline:
                assert option in content, f"{name} lacks {option}"
            # No fragment may leave AppArmor compiled into the active LSM set.
            assert 'CONFIG_SECURITY_APPARMOR=y' not in content, \
                f"{name} still compiles AppArmor into the active LSM set"

        # DEBUG_CREDENTIALS/DEBUG_NOTIFIERS depend on DEBUG_KERNEL; the brax3,
        # pinebook and gnu-free fragments disable DEBUG_KERNEL for production,
        # so olddefconfig would drop the checks there.  Only the variants that
        # keep DEBUG_KERNEL may claim them.
        for name in ('kernel-config', 'kernel-config-arm64',
                     'kernel-config-audio-studio'):
            content = Path(f'config/{name}').read_text()
            assert 'CONFIG_DEBUG_KERNEL=y' in content, \
                f"{name} must enable DEBUG_KERNEL for the cred/notifier checks"
            assert 'CONFIG_DEBUG_CREDENTIALS=y' in content, \
                f"{name} lacks CONFIG_DEBUG_CREDENTIALS"
            assert 'CONFIG_DEBUG_NOTIFIERS=y' in content, \
                f"{name} lacks CONFIG_DEBUG_NOTIFIERS"

    def test_kernel_configs_carry_storage_encryption(self):
        """Every kernel-config fragment must build the device-mapper core,
        dm-crypt, MD-RAID and the LUKS2 crypto algorithms INTO the kernel
        (=y), never as modules.

        The custom busybox initramfs (final/12) loads no modules, so an
        encrypted root chosen at install time (blfs/22 offers
        enableLuksAutomatedPartitioning) has to be unlockable from built-in
        drivers alone.  lfs/08-build-kernel.sh seeds .config from the
        fragment then runs `make olddefconfig`, which defaults every unnamed
        symbol to n -- the same trap the boot-block and hardening tests above
        document -- so each option must be named explicitly in all six
        variants.  Without CONFIG_DM_CRYPT the initramfs `cryptsetup
        luksOpen` cannot create the mapper node and the encrypted install
        never boots.
        """
        storage = (
            'CONFIG_MD=y',
            'CONFIG_BLK_DEV_MD=y',
            'CONFIG_BLK_DEV_DM=y',
            'CONFIG_DM_CRYPT=y',
            'CONFIG_CRYPTO_AES=y',
            'CONFIG_CRYPTO_XTS=y',
            'CONFIG_CRYPTO_SHA256=y',
        )
        variants = ('kernel-config', 'kernel-config-arm64',
                    'kernel-config-audio-studio', 'kernel-config-brax3',
                    'kernel-config-gnu-free', 'kernel-config-pinebook')
        for name in variants:
            content = Path(f'config/{name}').read_text()
            for option in storage:
                assert option in content, f"{name} lacks {option}"

    def test_kernel_stage_honors_hardening_knobs(self):
        """lfs/08-build-kernel.sh must re-apply the lockdown level and
        MODULE_SIG_FORCE from the flattened security.kernel_hardening.* config
        keys via the kernel's scripts/config helper, after copying the
        fragment and before `make olddefconfig`, on both the cross-compile and
        the native chroot paths.
        """
        content = Path('lfs/08-build-kernel.sh').read_text()
        assert 'LFS_CONFIG_SECURITY_KERNEL_HARDENING_LOCKDOWN' in content
        assert 'LFS_CONFIG_SECURITY_KERNEL_HARDENING_MODULE_SIG_FORCE' in content
        assert 'scripts/config' in content
        assert 'LOCKDOWN_KERNEL_FORCE_INTEGRITY' in content
        assert 'LOCKDOWN_KERNEL_FORCE_CONFIDENTIALITY' in content
        assert 'HARDEN_CMDS="$(resolve_hardening_cmds)"' in content
        # Cross-compile path applies the knobs before olddefconfig.
        assert 'eval "$HARDEN_CMDS"' in content
        assert content.index('eval "$HARDEN_CMDS"') < \
            content.index('$MAKE_CMD olddefconfig')
        # Native chroot heredoc bakes the resolved commands in ($HARDEN_CMDS
        # appears in both the cross-compile call and the generated script).
        assert content.count('$HARDEN_CMDS') >= 2

    def test_selinux_stage_builds_userspace_and_targeted_policy(self):
        """blfs/31 must build the userspace stack in dependency order,
        install the refpolicy targeted policy WITHOUT loading it into the
        build (host) kernel, write /etc/selinux/config from the resolved
        mode, drop /.autorelabel for the first-boot relabel, wire an
        early-boot policy load for both init systems, and integrate
        pam_selinux.  A resolved mode of 'disabled' must skip the stage.
        """
        content = Path('blfs/31-build-selinux.sh').read_text()
        # Component build order (dependency-first).  semodule-utils supplies
        # semodule_package, which refpolicy's modular build shells out to when
        # packaging each .mod+.fc into a .pp; without it the whole refpolicy
        # compile dies with `/usr/bin/semodule_package: No such file or
        # directory` / `Error 127` (nightly lg3d #51), so it must build before
        # refpolicy.
        order = ('libsepol', 'libselinux', 'audit', 'checkpolicy', 'secilc',
                 'libsemanage', 'policycoreutils', 'semodule-utils',
                 'refpolicy')
        positions = []
        for pkg in order:
            marker = f'run_build required {pkg} '
            assert marker in content, f"31 must build {pkg} as required"
            positions.append(content.index(marker))
        assert positions == sorted(positions), \
            "SELinux components must build in dependency order"
        # audit-userspace configure defaults python3 bindings to `auto` and,
        # finding python3-config in the chroot, hard-requires swig (absent),
        # which aborted the stage (ARM64 XFCE #93). SELinux does not need
        # audit's python bindings, so build_audit must pass --without-python3.
        assert '--without-python3' in content, \
            "build_audit must skip python3 bindings (they require swig)"
        # The policy is installed, never loaded from the build chroot.
        # refpolicy has no `targeted-conf` target: NAME comes from build.conf
        # and the module config is generated by `make conf` (running the
        # non-existent targeted-conf left modules.conf empty -> "No enabled
        # modules!", nightly lg3d #48).
        assert 'make conf' in content
        assert 'make targeted-conf' not in content
        assert "sed -i 's/^NAME = .*/NAME = targeted/' build.conf" in content
        assert 'make load' not in content, \
            "the stage must not load the policy into the host kernel"
        # run_build must catch a failing `make` inside the build function: a
        # function used as an `if`/`||` condition suspends errexit, so the
        # build runs in a standalone errexit subshell whose status is captured.
        assert '(set -e; "$fn")' in content
        # The chroot mkdir must NOT create /sys/fs/selinux: /sys is a live
        # sysfs mount there, so mkdir fails with EPERM and aborts the stage.
        assert 'mkdir -p /etc/selinux /var/log/audit' in content
        assert not [ln for ln in content.splitlines()
                    if not ln.lstrip().startswith('#')
                    and 'mkdir' in ln and '/sys/fs/selinux' in ln], \
            "the chroot mkdir must not create /sys/fs/selinux (EPERM on sysfs)"
        # Config, first-boot relabel and PAM integration.
        assert 'LFS_CONFIG_SECURITY_SELINUX_MODE' in content
        # The mode written is the *resolved* one.  Enforcing needs a way to
        # label the rootfs, and the published image shipped none (unsquashfs -s
        # prints "Number of xattr ids 0" and no file_contexts exists), so an
        # enforcing boot denies the boot path itself.  SELINUX_EFFECTIVE carries
        # the requested mode unless that precondition is unmet, and the config
        # records both so the gap stays auditable.
        assert 'SELINUX_EFFECTIVE="$SELINUX_MODE"' in content
        assert 'SELINUX=${SELINUX_EFFECTIVE}' in content
        assert 'effective=${SELINUX_EFFECTIVE}' in content
        assert ': >/.autorelabel' in content
        assert 'pam_selinux.so' in content
        # Early-boot wiring exists for both init systems.
        assert 'selinux-firstboot.service' in content
        assert '/etc/rc.d/init.d/selinux' in content
        assert 'load_policy' in content  # in the first-boot helper only
        # The first-boot relabel must never block an unattended boot.  fixfiles'
        # relabel() prompts "Do you wish to clean out the /tmp directory [N]?"
        # and blocks on `read` unless fullFlag is set, which only lowercase -f
        # does (capital -F sets FORCEFLAG, not fullFlag); and /.autorelabel
        # ships inside the read-only live squashfs, so the prompt fired on
        # every live boot and the lg3d ISO hung at runlevel S.  The helper must
        # feed EOF to fixfiles and skip the relabel on live media (/.live).
        assert 'fixfiles -F relabel </dev/null' in content
        assert '[ -d /.live ]' in content
        # Capability-gated skip.
        assert 'SELINUX_MODE = "disabled"' not in content
        assert 'mode is disabled' in content

    def test_security_hardening_selinux_block_reads_config_mode(self):
        """blfs/15 must re-assert the resolved mode, not hardcode permissive.

        The old block wrote SELINUX=permissive unconditionally, which ran
        AFTER blfs/31 and silently downgraded an enforcing build; it also
        shipped a broken default_contexts (system_r: user prefixes) and
        enabled allow_execstack/allow_execmod, weakening the posture.
        """
        content = Path('blfs/15-security-hardening.sh').read_text()
        assert 'SELINUX=permissive' not in content, \
            "the SELinux mode must come from config, not a hardcoded value"
        assert 'LFS_CONFIG_SECURITY_SELINUX_MODE' in content
        assert 'SELINUX=$SELINUX_MODE' in content
        assert 'SELINUXTYPE=$SELINUX_TYPE' in content
        assert 'allow_execstack' not in content
        assert 'system_r:unconfined_t' not in content

    def test_custom_sources_pin_selinux_stack(self):
        """packages/custom-sources.list must pin the upstream SELinux stack.

        BLFS ships no SELinux pages, so the pinned SELinuxProject 3.11
        components, refpolicy and audit-userspace are the stage's only
        source of truth (documented deviation from AGENTS.md rule 9).
        """
        content = Path('packages/custom-sources.list').read_text()
        for url_fragment in (
            'selinux/releases/download/3.11/libsepol-3.11.tar.gz',
            'selinux/releases/download/3.11/libselinux-3.11.tar.gz',
            'selinux/releases/download/3.11/libsemanage-3.11.tar.gz',
            'selinux/releases/download/3.11/checkpolicy-3.11.tar.gz',
            'selinux/releases/download/3.11/secilc-3.11.tar.gz',
            'selinux/releases/download/3.11/policycoreutils-3.11.tar.gz',
            'selinux/releases/download/3.11/semodule-utils-3.11.tar.gz',
            'refpolicy/releases/download/RELEASE_2_20260922/',
            'audit-userspace/archive/refs/tags/v4.2.1.tar.gz',
        ):
            assert url_fragment in content, f"missing pin: {url_fragment}"

    def test_blfs08_openssl_fips_build_is_gated(self):
        """blfs/08 must rebuild OpenSSL with the FIPS provider only when the
        resolved flag is on, run fipsinstall, drop the /etc/system-fips
        marker, and pass the flag through the chroot env (the inner script is
        a quoted heredoc, so the value must arrive via `env -i`).
        """
        content = Path('blfs/08-build-blfs-base.sh').read_text()
        assert 'enable-fips' in content
        assert 'openssl fipsinstall -out /etc/ssl/fipsmodule.cnf' in content
        assert '/usr/lib/ossl-modules/fips.so' in content
        assert ': >/etc/system-fips' in content
        # Gated on the resolved flag, and the flag is plumbed into the chroot.
        gate = 'if [ "${LFS_CONFIG_SECURITY_FIPS_ENABLED:-false}" = "true" ]'
        assert gate in content
        assert content.count('LFS_CONFIG_SECURITY_FIPS_ENABLED') >= 3
        assert 'LFS_CONFIG_SECURITY_FIPS_ENABLED="${LFS_CONFIG_SECURITY_FIPS_ENABLED:-false}"' in content
        # FIPS-mode, not a CMVP validation -- the stage must not overclaim.
        assert 'NOT a CMVP-certified validation' in content

    def test_kernel_configs_enable_crypto_fips(self):
        """Every kernel-config fragment must carry CONFIG_CRYPTO_FIPS=y.

        lfs/08 seeds .config from the fragment then runs `make olddefconfig`,
        which drops any unnamed symbol, so the option has to be explicit in
        all six variants.  Built-in (=y) so the kernel's FIPS power-on
        self-test runs before the initramfs when fips=1 is on the cmdline.
        """
        variants = ('kernel-config', 'kernel-config-arm64',
                    'kernel-config-audio-studio', 'kernel-config-brax3',
                    'kernel-config-gnu-free', 'kernel-config-pinebook')
        for name in variants:
            content = Path(f'config/{name}').read_text()
            assert 'CONFIG_CRYPTO_FIPS=y' in content, \
                f"{name} lacks CONFIG_CRYPTO_FIPS=y"

    def test_bootloader_appends_fips_to_kernel_cmdline(self):
        """final/13 must append fips=1 to the kernel cmdline when FIPS is on,
        and config/grub.cfg must use the clean ${LFS_KERNEL_CMDLINE}
        placeholder that final/13's sed actually substitutes -- the old
        ${LFS_KERNEL_CMDLINE:-quiet splash} form never matched, so the
        cmdline (and thus fips=1) silently never reached GRUB.
        """
        content = Path('final/13-create-bootloader.sh').read_text()
        assert 'KERNEL_CMDLINE="${LFS_CONFIG_KERNEL_CMDLINE:-quiet splash}"' in content
        assert 'if [ "${LFS_CONFIG_SECURITY_FIPS_ENABLED:-false}" = "true" ]' in content
        assert 'KERNEL_CMDLINE="$KERNEL_CMDLINE fips=1"' in content
        assert '|${KERNEL_CMDLINE}|g' in content
        grub = Path('config/grub.cfg').read_text()
        assert '${LFS_KERNEL_CMDLINE}' in grub
        assert '${LFS_KERNEL_CMDLINE:-' not in grub, \
            "grub.cfg must use the plain placeholder final/13 substitutes"

    def test_grub_initrd_matches_initramfs_output(self):
        """config/grub.cfg must point initrd at /boot/initramfs.img, the
        file final/12 actually writes (INITRAMFS_OUTPUT).

        It used to reference /boot/initramfs-${LFS_KERNEL_VERSION}.img, a
        name no stage ever creates, so the raw disk-image GRUB entry booted
        to "file not found" and dropped to the GRUB rescue shell.  The
        live/installer ISOs (final/15, final/14) and the QEMU smoke test
        bypass grub.cfg -- the smoke test extracts the initrd straight from
        the image -- which is why CI never caught it.  The kernel line keeps
        vmlinuz-${LFS_KERNEL_VERSION}, which IS created, so only the initrd
        token is asserted here.
        """
        grub = Path('config/grub.cfg').read_text()
        assert '/boot/initramfs.img' in grub
        assert 'initramfs-${LFS_KERNEL_VERSION}.img' not in grub, \
            "grub.cfg initrd must match final/12's initramfs.img output"

    def test_initramfs_mirrors_fips_marker(self):
        """final/12 must mirror /etc/system-fips into the initramfs when FIPS
        resolved on, and document that the kernel POST runs pre-initramfs
        (built-in crypto), so there is no module HMAC to carry.
        """
        content = Path('final/12-create-initramfs.sh').read_text()
        assert 'if [ "${LFS_CONFIG_SECURITY_FIPS_ENABLED:-false}" = "true" ]' in content
        assert '$INITRAMFS_DIR/etc/system-fips' in content
        assert '$LFS/etc/system-fips' in content
        assert 'power-on self-test' in content

    def test_blfs15_sysctl_set_is_expanded(self):
        """Phase 4 must deepen the sysctl baseline toward KSPP/CIS L1-L2.

        Adds BPF-JIT restriction, a non-zero mmap_min_addr (NULL-deref
        hardening) and IPv6 RA rejection.  The unprivileged-userns knobs are
        documented but left commented because forcing them off breaks
        sandboxed browsers, Flatpak and rootless containers.
        """
        content = Path('blfs/15-security-hardening.sh').read_text()
        assert 'net.core.bpf_jit_enable = 0' in content
        assert 'net.core.bpf_jit_harden = 2' in content
        assert 'vm.mmap_min_addr = 65536' in content
        assert 'net.ipv6.conf.all.accept_ra = 0' in content
        # userns controls documented but not forced (would break containers)
        assert 'kernel.unprivileged_userns_clone = 0' in content
        assert 'user.max_user_namespaces = 0' in content
        # both must be commented out, not live
        assert '\n# kernel.unprivileged_userns_clone = 0' in content
        assert '\n# user.max_user_namespaces = 0' in content

    def test_blfs15_disables_core_dumps_and_hardens_fstab(self):
        """Phase 4 adds a systemd-coredump off-switch (gated on the
        disable_core_dumps knob) and an idempotent fstab mount-option
        hardener: nodev/nosuid/noexec on /tmp,/var/tmp,/dev/shm,
        nodev/nosuid on /home, hidepid=2 on /proc.
        """
        content = Path('blfs/15-security-hardening.sh').read_text()
        # core-dump restriction, gated on the privacy knob
        assert 'LFS_CONFIG_SECURITY_PRIVACY_DISABLE_CORE_DUMPS' in content
        assert '/etc/systemd/coredump.conf' in content
        assert 'Storage=none' in content
        # fstab hardening via awk, hitting the CIS mount points
        assert 'Hardening /etc/fstab mount options' in content
        assert 'hidepid=2' in content
        assert 'ensure("nodev")' in content
        assert 'ensure("nosuid")' in content
        assert 'ensure("noexec")' in content
        for mp in ('/tmp', '/var/tmp', '/dev/shm', '/home', '/proc'):
            assert f'$2 == "{mp}"' in content, f"fstab hardener ignores {mp}"

    def test_runtime_hardening_stage_builds_tools_if_present(self):
        """blfs/32 must follow the blfs/16 build-if-source-present idiom,
        gate each tool on its LFS_CONFIG_SECURITY_* knob, plumb those knobs
        through the chroot env (the inner script is a quoted heredoc), and
        wire aide/usbguard config only when the binary exists.
        """
        content = Path('blfs/32-runtime-hardening.sh').read_text()
        assert content.startswith('#!/bin/bash')
        assert 'set -euo pipefail' in content
        # build-if-present globs matching _archive_filename() output
        assert 'fail2ban-*.tar.gz' in content
        assert 'rkhunter-*.tar.gz' in content
        assert 'lynis-*.tar.gz' in content
        # per-tool knobs
        assert 'LFS_CONFIG_SECURITY_FAIL2BAN_ENABLED' in content
        assert 'LFS_CONFIG_SECURITY_HIDS_ENABLED' in content
        assert 'LFS_CONFIG_SECURITY_USBGUARD_ENABLED' in content
        # knobs plumbed into the chroot via env -i
        assert '/usr/bin/env -i' in content
        assert 'LFS_CONFIG_SECURITY_HIDS_ENABLED="${LFS_CONFIG_SECURITY_HIDS_ENABLED:-true}"' in content
        # aide/usbguard wired only when present, never built here
        assert 'command -v aide' in content
        assert 'command -v usbguard' in content
        assert 'usbguard generate-policy' in content
        # fail2ban jail + rkhunter baseline + lynis symlink
        assert '/etc/fail2ban/jail.local' in content
        assert 'rkhunter --propupd' in content
        assert '/usr/local/bin/lynis' in content
        # lynis installs under /usr/local, which the LFS base rootfs never
        # creates (lfs/05a makes /usr/share only); the block must mkdir
        # /usr/local/bin BEFORE the symlink or `ln -sf` dies ENOENT and fails
        # the whole runtime-hardening stage (lg3d Nightly #52).
        assert 'mkdir -p /usr/local/share/lynis /usr/local/bin' in content
        assert content.index('mkdir -p /usr/local/share/lynis /usr/local/bin') \
            < content.index('ln -sf /usr/local/share/lynis/lynis /usr/local/bin/lynis')

    def test_custom_sources_pin_runtime_hardening_stack(self):
        """fail2ban/lynis must use the /archive/refs/tags/ URL form so
        _archive_filename() derives a repo-prefixed on-disk name that the
        stage's <pkg>-*.tar.gz glob can match; the bare /archive/<tag> form
        would land as "1.1.0.tar.gz" and never match.
        """
        content = Path('packages/custom-sources.list').read_text()
        for url_fragment in (
            'fail2ban/fail2ban/archive/refs/tags/1.1.0.tar.gz',
            'CISOfy/lynis/archive/refs/tags/3.1.1.tar.gz',
            'rkhunter/rkhunter/1.4.6/rkhunter-1.4.6.tar.gz',
        ):
            assert url_fragment in content, f"missing pin: {url_fragment}"
        # the non-matching bare form must NOT be pinned
        assert 'fail2ban/archive/1.1.0.tar.gz' not in content

    def test_bootloader_arms_ima_evm_in_fix_mode_for_measured_boot(self):
        """Phase 5: final/13 adds the IMA/EVM cmdline only when
        boot_integrity.measured_boot is on, and arms appraisal in FIX mode
        (label, never deny) so a first boot cannot brick the system.
        """
        content = Path('final/13-create-bootloader.sh').read_text()
        gate = 'if [ "${LFS_CONFIG_SECURITY_BOOT_INTEGRITY_MEASURED_BOOT:-false}" = "true" ]'
        assert gate in content
        assert 'ima_policy=appraise ima_appraise=fix evm=fix' in content
        # fix (provisioning) mode, not enforce -- must never brick
        assert 'ima_appraise=enforce' not in content
        # the gate defaults to false so the stock cmdline is unchanged
        assert 'MEASURED_BOOT:-false' in content

    def test_bootloader_secure_boot_signing_is_gated_and_conservative(self):
        """Phase 5: Secure Boot signing is opt-in (secure_boot, default off),
        signs with a MOK via sbsign, and only emits the mokutil enrollment
        step (never writes the firmware key DB).  Missing tools warn, not fail.
        """
        content = Path('final/13-create-bootloader.sh').read_text()
        gate = 'if [ "${LFS_CONFIG_SECURITY_BOOT_INTEGRITY_SECURE_BOOT:-false}" = "true" ]'
        assert gate in content
        assert 'sbsign' in content
        assert 'MOK' in content
        assert 'mokutil --import' in content
        # conservative: absent tools are a warning, not a hard failure
        assert 'sbsign absent in target' in content
        assert 'leaving kernel unsigned' in content
        # must not attempt firmware key enrollment itself
        assert 'efi-updatevar' not in content

    def test_security_hardening_provisions_ima_evm_when_measured_boot(self):
        """Phase 5: blfs/15 supplies the userspace half of measured boot,
        gated on the same knob: an IMA policy, an EVM HMAC key, and a
        boot-time loader wired for BOTH systemd and sysvinit.
        """
        content = Path('blfs/15-security-hardening.sh').read_text()
        gate = 'if [ "${LFS_CONFIG_SECURITY_BOOT_INTEGRITY_MEASURED_BOOT:-false}" = "true" ]'
        assert gate in content
        assert '/etc/ima/ima-policy' in content
        assert 'evm-key.pem' in content
        assert '/usr/sbin/ima-evm-load.sh' in content
        # both init systems wired
        assert '/etc/systemd/system/ima-evm-load.service' in content
        assert '/etc/rc.d/init.d/ima-evm-load' in content
        # fix-mode framing + the loader writes the kernel IMA policy
        assert 'fix mode' in content
        assert '/sys/kernel/security/ima/policy' in content

    def test_validate_gates_hardening_compliance_when_enabled(self):
        """Phase 7: final/16 section 13 re-checks the hardening controls
        on the finished rootfs, but only when the build enabled security
        hardening, and a missing control degrades to a warning unless
        security.compliance.fail_on_gap is true.
        """
        content = Path('final/16-validate-build.sh').read_text()
        # gated on SECURITY_HARDENING so minimal/server stay green
        assert 'HARDENING="${SECURITY_HARDENING:-false}"' in content
        assert 'if [ "$HARDENING" = "true" ]; then' in content
        # the fail_on_gap switch drives log_fail vs log_warn
        assert 'FAIL_ON_GAP="${LFS_CONFIG_SECURITY_COMPLIANCE_FAIL_ON_GAP:-false}"' in content
        assert 'compliance_gap()' in content
        assert 'log_fail "$1 (compliance.fail_on_gap=true)"' in content
        assert 'log_warn "$1 (compliance.fail_on_gap=false)"' in content
        # every asserted control appears
        assert 'CONFIG_LOCKDOWN_KERNEL_FORCE_INTEGRITY=y' in content
        assert 'CONFIG_MODULE_SIG_FORCE=y' in content
        assert "grep -q '^-e 2' \"$LFS/etc/audit/rules.d/hardening.rules\"" in content
        assert "grep -q 'policy drop' \"$LFS/etc/nftables.conf\"" in content
        assert 'install usb-storage /bin/false' in content
        # SELinux and FIPS assertions are conditional on their resolved knobs
        assert 'LFS_CONFIG_SECURITY_SELINUX_MODE' in content
        assert '^SELINUX=enforcing' in content
        assert 'LFS_CONFIG_SECURITY_FIPS_ENABLED' in content
        assert '$LFS/etc/system-fips' in content

    def test_compliance_evidence_stage_is_best_effort_and_opt_in(self):
        """Phase 7: final/17 runs lynis/openscap only when present, records
        a JSON evidence manifest, and NEVER fails the build (the hard gate
        is final/16).  It audits through a chroot only as root.
        """
        content = Path('final/17-compliance-evidence.sh').read_text()
        assert content.startswith('#!/bin/bash')
        assert 'set -euo pipefail' in content
        # reads the requested profiles from the flattened config var
        assert 'LFS_CONFIG_SECURITY_COMPLIANCE_PROFILES' in content
        # writes a manifest and records each run
        assert 'compliance-evidence.json' in content
        assert 'record_run()' in content
        # both scanners, build-if-present
        assert '/usr/local/bin/lynis' in content
        assert '/usr/bin/oscap' in content
        assert 'xccdf eval' in content
        # chroot only as root; never aborts the build
        assert 'id -u' in content
        assert 'chroot "$LFS"' in content
        assert content.rstrip().endswith('exit 0')

    def test_qemu_boot_smoke_roots_disk_image_on_real_partition(self):
        """The disk-image boot must target the real root partition and
        tolerate the empty-disk switch_root panic.

        host/03-create-disk-image.sh lays the image out as p1=ESP(/boot),
        p2=swap, p3=root, so the old root=/dev/sda2 pointed at swap.  And
        because host/03 umounts the image before anything is installed,
        the root partition is empty: the initramfs reaches userspace
        ("Mounting root:") but then panics switching into an empty /mnt.
        For a .img that trailing panic is expected; for a live ISO (real
        squashfs root) a panic stays fatal.
        """
        content = Path('tools/qemu-boot-smoke.sh').read_text()
        assert 'ROOT_DEV="${ROOT_DEV:-/dev/sda3}"' in content
        assert ':-/dev/sda2' not in content, \
            "disk image root must not be the swap partition (sda2)"
        assert 'p3 is the root filesystem' in content
        assert 'ARTIFACT_TYPE=img' in content
        assert 'ARTIFACT_TYPE=iso' in content
        assert 'disk image root is empty by design' in content
        assert 'Kernel panic during boot' in content

    def test_no_offline_man_pages_in_blfs_meson(self):
        """No BLFS meson build may request man pages with -D man=true.

        gtk3 and polkit rendered man pages with xsltproc against a
        network DocBook XSL URL; no stage installs docbook-xsl and the
        chroot is offline (xsltproc runs --nonet), so -D man=true aborted
        the xorg stage for every desktop profile with "Attempt to load
        network entity" (Nightly #224).  Only comments may mention it.
        """
        for script in sorted(Path('blfs').glob('*.sh')):
            for lineno, line in enumerate(
                    script.read_text().splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith('#'):
                    continue
                assert '-D man=true' not in stripped, \
                    f"{script}:{lineno} builds man pages offline"

    def test_gtk4_disables_offline_gstreamer_media_backend(self):
        """gtk4 must not try to fetch its gstreamer media backend online.

        gtk4's media-gstreamer feature defaults to auto, so with no
        gstreamer-player-1.0 in the offline chroot meson fell back to the
        gstreamer-full.wrap subproject and died with "Git program not
        found, cannot download gstreamer-full.wrap via git", aborting the
        xorg stage for full/gnome/kde/java-dev (Nightly #226).  The build
        must probe for gstreamer and disable the backend when absent, and
        keep the --wrap-mode=nofallback offline guard pango/08a/09b use.
        """
        content = Path('blfs/08b-build-xorg.sh').read_text()
        fn = content.split('build_commands_gtk4() {', 1)[1]
        fn = fn.split('\n}\n', 1)[0]
        assert 'media_gst=disabled' in fn, \
            "gtk4 must default the gstreamer media backend to disabled"
        assert 'gstreamer-player-1.0' in fn, \
            "gtk4 must probe gstreamer before enabling the media backend"
        assert '-D media-gstreamer="$media_gst"' in fn, \
            "gtk4 must pass the probed media-gstreamer feature to meson"
        assert '--wrap-mode=nofallback' in fn, \
            "gtk4 must keep the offline wrap guard (no git subproject fetch)"

    def test_find_archive_survives_variant_tarballs(self, tmp_path):
        """find_archive must skip docs variants and survive case and
        underscore tarball names.

        Nightly #161 died in lfs-system right after perl with
        "=== Building python-3.13.7-docs-html ===" followed by
        "./configure: No such file or directory": the old prefix glob
        returned the first alphabetical match, and the documentation
        tarball sorts before Python-3.13.7.tar.xz.  The lookup must
        also survive capitalized names (Python-3.13.7.tar.xz,
        XML-Parser), underscores (flit_core) and oddball layouts
        (tcl8.6.16-src, expect5.45.4, icu4c .tgz).
        """
        import re

        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        match = re.search(r'^find_archive\(\) \{\n.*?^\}\n', content,
                          re.DOTALL | re.MULTILINE)
        assert match, "05b must define find_archive"
        fn_text = match.group(0)

        for name in ('Python-3.13.7.tar.xz',
                     'python-3.13.7-docs-html.tar.bz2',
                     'tcl8.6.16-src.tar.gz',
                     'tcl8.6.16-html.tar.gz',
                     'expect5.45.4.tar.gz',
                     'flit_core-3.12.0.tar.gz',
                     'icu4c-77_1-src.tgz'):
            (tmp_path / name).touch()

        probe = tmp_path / 'probe.sh'
        probe.write_text(
            '#!/bin/bash\nset -u\n' + fn_text +
            'cd "$1"\n'
            'for b in python tcl expect flit-core icu4c nosuchpkg; do\n'
            '    r=$(find_archive "$b")\n'
            '    echo "${b}=${r}"\n'
            'done\n')
        result = subprocess.run(['bash', str(probe), str(tmp_path)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        picks = dict(line.split('=', 1) for line in
                     result.stdout.splitlines() if '=' in line)
        assert picks['python'] == 'Python-3.13.7.tar.xz', \
            "python must resolve to the buildable sources, not docs"
        assert picks['tcl'] == 'tcl8.6.16-src.tar.gz', \
            "tcl must prefer the -src archive over the -html docs"
        assert picks['expect'] == 'expect5.45.4.tar.gz'
        assert picks['flit-core'] == 'flit_core-3.12.0.tar.gz'
        assert picks['icu4c'] == 'icu4c-77_1-src.tgz'
        assert picks['nosuchpkg'] == ''

    def test_all_stages_use_variant_safe_find_archive(self):
        """Every stage that resolves source tarballs by package name
        must use the variant-safe helper, never the old prefix glob
        that matched documentation tarballs and missed .tgz, case and
        underscore variants."""
        legacy = 'compgen -G "${1}-*.tar.*"'
        scripts = [
            'lfs/05b-build-lfs-system.sh',
            'lfs/06a-init-system.sh',
            'lfs/06c-init-openrc.sh',
            'lfs/06d-init-runit.sh',
            'lfs/06e-init-s6.sh',
            'blfs/08-build-blfs-base.sh',
            'blfs/08a-build-blfs-libs.sh',
            'blfs/08b-build-xorg.sh',
            'blfs/08c-build-wayland.sh',
            'blfs/08d-build-display-manager.sh',
            'blfs/09a-build-xfce.sh',
            'blfs/09b-build-gnome.sh',
            'blfs/09c-build-kde.sh',
            'blfs/09d-build-lxqt.sh',
            'blfs/23-basic-networking.sh',
            'blfs/24-multimedia.sh',
            'blfs/25-server.sh',
            'blfs/26-printing-scanning.sh',
            'blfs/29-build-calamares.sh',
        ]
        for script in scripts:
            content = Path(script).read_text()
            assert legacy not in content, \
                f"{script} still uses the legacy prefix-glob lookup"
            assert "tr '[:upper:]' '[:lower:]' | tr '_' '-'" in content, \
                f"{script} lacks the case/underscore-safe lookup"
            assert '"$prefix_lc"-[0-9]*) tier1+=("$f")' in content, \
                f"{script} must prefer name-<version> tarballs"

    def test_stage14_seeds_installed_registry_from_sources(self):
        """Stage 14 must seed installed.list with versions resolved
        from the build's source tarballs, not just a hardcoded table.

        Without a seeded installed registry, lpm list/upgrade/verify
        are useless on the finished system.
        """
        content = Path('blfs/14-create-base-packages.sh').read_text()

        # Same name-version split rule as LPM itself: the version part
        # must start with a digit.
        assert '[a-zA-Z0-9._+-]+)-([0-9]' in content, \
            "Stage 14 must reuse the LPM name-version regex"
        assert '"$LFS/sources"' in content, \
            "Versions must come from the tarballs actually built"
        assert 'resolve_version()' in content

        # installed.list is seeded, merging idempotently (existing
        # non-seeded entries win, seeded entries are refreshed).
        assert 'INSTALLED_FILE="$LFS/var/lib/lpm/installed.list"' in content
        assert 'Seeding installed registry' in content

        # base-packages.list stays (autoremove depends on it).
        assert 'base-packages.list' in content

        # The repository manifest is exported for the release
        # pipeline, with checksum and optional signature.
        assert 'lpm-repo' in content
        assert 'packages.list.sha256' in content
        assert '--detach-sign' in content

    def test_lfs_update_is_hardened_and_init_agnostic(self):
        """lfs-update must fetch with curl first, never hardcode the
        system version, and avoid systemctl (sysvinit profiles)."""
        content = Path('blfs/18-system-updater.sh').read_text()

        # curl-first fetch with wget fallback.
        assert 'fetch_url()' in content
        fetch = content.split('fetch_url()')[1].split('\n}\n')[0]
        assert fetch.index('curl') < fetch.index('wget'), \
            "fetch_url must prefer curl and fall back to wget"

        # No hardcoded version write; the marker only moves when the
        # repo manifest declares a version.
        assert 'echo "13.0" > "$VERSION_FILE"' not in content
        assert 'declared_version' in content

        # status must not assume systemd.
        assert 'systemctl' not in content
        assert 'count_upgradable' in content

        # Weekly check only when a cron.weekly directory exists.
        assert 'cron.weekly/lfs-update-check' in content
        assert '-d "$LFS/etc/cron.weekly"' in content

    def test_shellcheck_on_compliance_scripts(self):
        """shellcheck must be clean on every script touched by the
        compliance remediation."""
        try:
            subprocess.run(['shellcheck', '--version'],
                           capture_output=True, check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            pytest.skip("shellcheck not installed")

        scripts = [
            'lfs/05b-build-lfs-system.sh',
            'lfs/07-configure-lfs.sh',
            'lfs/08-build-kernel.sh',
            'blfs/08-build-blfs-base.sh',
            'final/16-validate-build.sh',
        ]
        for script in scripts:
            assert Path(script).exists(), f"{script} missing"
            result = subprocess.run(
                ['shellcheck', script],
                capture_output=True,
                text=True
            )
            assert result.returncode == 0, \
                f"shellcheck failed on {script}:\n{result.stdout}"


class TestBLFSErrorPolicyGuardrails:
    """Wave 2 guardrails (audit finding F-07).

    Every BLFS stage must classify packages with run_build
    required/optional instead of masking failures, run the chroot
    with a clean environment, and stay shellcheck clean on both the
    outer script and the inner heredoc payload.
    """

    WAVE2_SCRIPTS = [
        'blfs/08a-build-blfs-libs.sh',
        'blfs/08b-build-xorg.sh',
        'blfs/08c-build-wayland.sh',
        'blfs/08d-build-display-manager.sh',
        'blfs/09a-build-xfce.sh',
        'blfs/09b-build-gnome.sh',
        'blfs/09c-build-kde.sh',
        'blfs/09d-build-lxqt.sh',
        'blfs/23-basic-networking.sh',
        'blfs/24-multimedia.sh',
        'blfs/25-server.sh',
        'blfs/26-printing-scanning.sh',
        'blfs/29-build-calamares.sh',
        'blfs/21-luks-encryption.sh',
    ]

    # Tarball base names that differ from the script package name.
    ALIASES = {
        'glib2': ['glib'],
        # glib2-gir is the book's second glib2 install pass (the
        # introspection data); it re-extracts the very same glib
        # tarball, so it resolves through the glib base name.
        'glib2-gir': ['glib'],
        'icu': ['icu4c'],
        'libelf': ['elfutils'],
        'libyaml': ['yaml'],
        'linux-pam': ['Linux-PAM'],
        'lm-sensors': ['lm_sensors'],
        'wxWidgets': ['wxWidgets', 'wxwidgets'],
        'rust': ['rustc'],
        'mesa': ['Mesa', 'mesa'],
        'gtk3': ['gtk-3'],
        'gtk4': ['gtk-4'],
        'libsoup3': ['libsoup'],
        'apache': ['httpd'],
        'qt6': ['qt-everywhere-src'],
        'networkmanager': ['NetworkManager'],
        'lmdb': ['LMDB_0.9.33'],
        'liburcu': ['userspace-rcu'],
        'lvm2': ['LVM2'],
        'spirv-headers': ['SPIRV-Headers'],
        'spirv-tools': ['SPIRV-Tools'],
    }

    # Packages provided by another stage or by the LFS base system.
    PROVIDED_ELSEWHERE = {
        'sqlite',  # LFS chapter 8
        'curl',    # blfs/08-build-blfs-base.sh
    }

    def test_blfs_stages_define_error_policy(self):
        """Every wave 2 stage defines run_build and uses it."""
        for script in self.WAVE2_SCRIPTS:
            content = Path(script).read_text()
            assert 'run_build()' in content, \
                f"{script} must define the run_build policy wrapper"
            assert 'aborting stage' in content, \
                f"{script} must abort on required package failure"
            assert 'run_build required' in content, \
                f"{script} must classify required packages"

    def test_blfs_stages_have_no_build_masking(self):
        """No build_pkg call may be masked with '|| log_warning'
        and a missing source archive must fail the build."""
        import re

        masked_re = re.compile(
            r'build_(?:xfce_)?pkg\s[^\n]*\|\|')
        for script in self.WAVE2_SCRIPTS:
            content = Path(script).read_text()
            assert not masked_re.search(content), \
                f"{script} masks package build failures"
            assert 'Source archive missing for $pkg; skipping' \
                not in content, \
                f"{script} silently skips missing source archives"

    def test_blfs_stages_run_chroot_with_clean_env(self):
        """The chroot invocation must wipe the host environment."""
        for script in self.WAVE2_SCRIPTS:
            content = Path(script).read_text()
            assert 'chroot "$LFS" /usr/bin/env -i' in content, \
                f"{script} must run the inner script with env -i"

    def test_required_packages_have_sources(self):
        """Every required package must resolve to a tarball listed in
        packages/stable/12.4/sources.list or its override companion
        packages/custom-sources.list.

        The stable list is generated from the official wget-lists and is
        a curated subset, so packages the BLFS book needs but the
        wget-list omits (the x7lib chapter: xtrans, libFS, libICE,
        libSM, libXt, libXmu, libXaw, libXfont2, libXft, libXxf86dga,
        libxshmfence, libXpresent and font-util) are pinned in
        custom-sources.list instead.  builder.py merges both files
        (custom entries win) into the generated packages/sources.list
        the downloader consumes, so a pin in either file means the
        archive is fetched (Nightly #213).
        """
        import re

        sources = (
            Path('packages/stable/12.4/sources.list').read_text()
            + Path('packages/custom-sources.list').read_text()
        )
        call_re = re.compile(r'run_build\s+required\s+(\S+)')
        loop_re = re.compile(
            r'for pkg in ([^;\n]+); do\n\s*run_build required "\$pkg"')

        for script in self.WAVE2_SCRIPTS:
            content = Path(script).read_text()
            required = set()
            for pkg in call_re.findall(content):
                if pkg.startswith('"$'):
                    # Loop variable: resolve the literal package list.
                    loop_match = loop_re.search(content)
                    assert loop_match, \
                        f"{script}: required {pkg} outside a resolvable " \
                        "loop"
                    required.update(loop_match.group(1).split())
                else:
                    required.add(pkg.strip('"'))
            for pkg in required:
                if pkg in self.PROVIDED_ELSEWHERE:
                    continue
                bases = self.ALIASES.get(pkg, [pkg])
                found = any(
                    f"/{base}-" in sources or f"/{base}." in sources
                    for base in bases)
                assert found, \
                    f"{script}: required package {pkg} has no source " \
                    f"in packages/stable/12.4/sources.list"

    def test_shellcheck_on_wave2_scripts(self):
        """shellcheck must be clean on the outer scripts and on the
        inner heredoc payloads of every wave 2 stage."""
        import re

        try:
            subprocess.run(['shellcheck', '--version'],
                           capture_output=True, check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            pytest.skip("shellcheck not installed")

        inner_re = re.compile(
            r"cat <<'INNEREOF' \| run_privileged tee.*?\n(.*?)^INNEREOF$",
            re.DOTALL | re.MULTILINE)

        for script in self.WAVE2_SCRIPTS:
            result = subprocess.run(
                ['shellcheck', script],
                capture_output=True,
                text=True
            )
            assert result.returncode == 0, \
                f"shellcheck failed on {script}:\n{result.stdout}"

            content = Path(script).read_text()
            match = inner_re.search(content)
            assert match, f"{script} has no INNEREOF heredoc"
            with tempfile.NamedTemporaryFile(
                    mode='w', suffix='.sh', delete=False) as tmp:
                tmp.write(match.group(1))
                tmp_path = tmp.name
            try:
                result = subprocess.run(
                    ['shellcheck', tmp_path],
                    capture_output=True,
                    text=True
                )
                assert result.returncode == 0, \
                    f"shellcheck failed on inner payload of " \
                    f"{script}:\n{result.stdout}"
            finally:
                os.unlink(tmp_path)


class TestNightly213StageGuardrails:
    """Guardrails for the Nightly #213 blfs-libs / xorg ordering fixes.

    Run #213 lost six jobs to three independent ordering and
    error-reporting defects:

    * mesa was built by blfs-libs (08a) before wayland-scanner existed,
      so meson aborted with "Dependency wayland-scanner not found";
    * libinput was built before libevdev, and the generic build_pkg
      swallowed the meson failure behind a bogus "installed" message;
    * the xorg stage never built the x7lib chapter (libFS, libICE,
      libSM, libXt, libXmu, libXaw, libXfont2, libXft, libXxf86dga,
      libxshmfence, libXpresent), libxcvt, font-util, or libepoxy
      before xorg-server.

    These tests pin the corrected ordering so a future reshuffle cannot
    silently reintroduce the failures.
    """

    LIBS = Path('blfs/08a-build-blfs-libs.sh')
    XORG = Path('blfs/08b-build-xorg.sh')
    WAYLAND = Path('blfs/08c-build-wayland.sh')
    SOURCES = Path('packages/custom-sources.list')

    # x7lib chapter libraries the xorg stage gained in Nightly #213.
    X7LIB = ('xtrans', 'libFS', 'libICE', 'libSM', 'libXt', 'libXmu',
             'libXaw', 'libXfont2', 'libXft', 'libXxf86dga',
             'libxshmfence', 'libXpresent')

    @staticmethod
    def _body(content, name):
        """Return the source of a shell function definition.

        The leading newline keeps rebuild_pkg() from matching build_pkg
        and the closing brace line ends the slice.
        """
        start = content.index(f'\n{name}() {{')
        end = content.index('\n}\n', start)
        return content[start:end]

    @staticmethod
    def _build_pos(content, mode, pkg):
        """Return the offset of a run_build call, ignoring its options.

        Matching the bare 'run_build <mode> <pkg>\\n' form made the
        ordering assertions break the moment a package needed extra
        meson options, which Nightly #215 added to libevdev, libwacom
        and libinput.  The ordering is what matters, not the flags.
        """
        match = re.search(rf'^run_build {mode} {re.escape(pkg)}\b',
                          content, re.MULTILINE)
        return match.start() if match else -1

    def test_libevdev_precedes_libinput(self):
        """libinput's meson build hard-requires libevdev (Nightly #213:
        "Dependency libevdev not found")."""
        content = self.LIBS.read_text()
        evdev = self._build_pos(content, 'required', 'libevdev')
        libinput = self._build_pos(content, 'required', 'libinput')
        assert evdev != -1, "libevdev build missing from blfs-libs"
        assert libinput != -1, "libinput build missing from blfs-libs"
        assert evdev < libinput, \
            "libevdev must be built before libinput (Nightly #213)"

    def test_wayland_precedes_wayland_protocols(self):
        """wayland-protocols' meson build looks up wayland-scanner, so
        wayland must be installed first (Nightly #213)."""
        content = self.LIBS.read_text()
        wayland = content.find('run_build required wayland\n')
        protocols = content.find('run_build required wayland-protocols\n')
        assert wayland != -1, "wayland build missing from blfs-libs"
        assert protocols != -1, \
            "wayland-protocols build missing from blfs-libs"
        assert wayland < protocols, \
            "wayland must be built before wayland-protocols (#213)"

    def test_mesa_not_built_by_blfs_libs(self):
        """mesa belongs to the xorg stage (08b): the book lists the Xorg
        Libraries as a REQUIRED mesa dependency and its wayland platform
        needs wayland-scanner.  Building it in 08a aborted meson with
        "Dependency wayland-scanner not found" (Nightly #213)."""
        content = self.LIBS.read_text()
        assert 'run_build required mesa' not in content, \
            "mesa must be built by the xorg stage (08b), not blfs-libs"
        assert 'build_commands_mesa()' not in content, \
            "the mesa build function must live in the xorg stage (08b)"

    def test_glib2_gir_second_pass_follows_first(self):
        """The book reinstalls glib2 for its introspection data; without
        GObject-2.0.gir, libgudev and gtk4 die with "Couldn't find
        include 'GObject-2.0.gir'" (Nightly #213).  gobject-introspection
        must sit between the two glib2 passes."""
        content = self.LIBS.read_text()
        assert 'build_glib2_gir()' in content
        first = content.find('run_build required glib2\n')
        gir = content.find('run_build required glib2-gir\n')
        introspection = content.find(
            'run_build required gobject-introspection\n')
        assert first != -1 and gir != -1 and introspection != -1
        assert first < introspection < gir, \
            "gobject-introspection must run between the glib2 passes"

    def test_xorg_stage_builds_x7lib_chapter(self):
        """The xorg stage must build the x7lib libraries mesa and the
        toolkits link against; they were missing entirely before the
        Nightly #213 ordering audit."""
        content = self.XORG.read_text()
        for pkg in self.X7LIB:
            assert f'run_build required {pkg}\n' in content, \
                f"{pkg} missing from the xorg stage (Nightly #213)"

    def test_xtrans_precedes_libx11(self):
        """libX11's configure hard-requires the xtrans pkg-config module,
        so xtrans cannot wait for the extension-library phase: building it
        after libX11 aborted the xorg stage with "Package requirements
        (xproto >= 7.0.25 xextproto xtrans ...) were not met: Package
        'xtrans' not found" and took all eight desktop profiles with it
        (Nightly #221).  The book reaches the same order from the other
        direction - xtrans is the first line of lib-7.md5."""
        content = self.XORG.read_text()
        xtrans = self._build_pos(content, 'required', 'xtrans')
        libx11 = self._build_pos(content, 'required', 'libX11')
        assert xtrans != -1, "xtrans build missing from the xorg stage"
        assert libx11 != -1, "libX11 build missing from the xorg stage"
        assert xtrans < libx11, \
            "xtrans must be built before libX11 (Nightly #221)"
        # Exactly one build site: a second, later call would satisfy the
        # ordering assertion while the first one still ran too late.
        assert content.count('run_build required xtrans') == 1

    def test_xorg_server_deps_precede_server(self):
        """libxcvt and font-util are REQUIRED by xorg-server and libepoxy
        feeds its glamor module; all three must be built before the
        server (Nightly #213)."""
        content = self.XORG.read_text()
        server = content.find('run_build required xorg-server\n')
        assert server != -1, "xorg-server build missing from the stage"
        for pkg in ('libxcvt', 'font-util', 'libepoxy'):
            pos = content.find(f'run_build required {pkg}\n')
            assert pos != -1, \
                f"{pkg} build missing from the xorg stage"
            assert pos < server, \
                f"{pkg} must be built before xorg-server (Nightly #213)"

    def test_new_xorg_tarballs_are_pinned(self):
        """The x7lib chapter, libxcvt and font-util are absent from the
        official wget-list snapshot, so they must be pinned in
        custom-sources.list for the downloader to fetch them
        (Nightly #213)."""
        import re

        content = self.SOURCES.read_text()
        for pkg in self.X7LIB + ('libxcvt', 'font-util'):
            assert re.search(rf'/{re.escape(pkg)}-\d', content), \
                f"{pkg} tarball not pinned in custom-sources.list"

    def test_build_pkg_propagates_failures(self):
        """run_build calls build_pkg from an "if" condition, which
        suspends set -e for the whole call; every build branch must
        chain with && and record a non-zero rc, or a failed meson/ninja
        falls through to log_success.  Nightly #213 hid libinput's
        "Dependency libevdev not found" behind a bogus success."""
        for script in (self.LIBS, self.XORG, self.WAYLAND):
            fn = self._body(script.read_text(), 'build_pkg')
            assert 'rc=1' in fn, \
                f"{script}: build_pkg must capture the failure rc"
            assert 'if [ "$rc" -ne 0 ]; then' in fn, \
                f"{script}: build_pkg must return non-zero on failure"

    def test_lpm_repos_write_is_privileged(self):
        """The repos.d directories are root-owned, so the unprivileged CI
        user must write default.conf through the privileged wrapper; a
        bare redirection died with "Permission denied" (Nightly #213)."""
        content = Path('blfs/19-lpm.sh').read_text()
        assert '$run_privileged tee "$target/etc/lpm/repos.d/default.conf"' \
            in content, \
            "the repos.d default.conf write must go through run_privileged"


class TestNightly214StageGuardrails:
    """Guardrails for the Nightly #214 all-profile failure classes.

    Run #214 lost all thirteen jobs to four independent defects:

    * a stale gobject-introspection 1.82.0 pin in custom-sources.list
      overrode the book's 1.84.0, and pango 1.56.4 hard-requires
      >= 1.83.2, so every desktop profile aborted blfs-libs;
    * the branding stage wrote into the root-owned $LFS tree as the
      unprivileged builder user and died on its first mkdir, taking
      both minimal profiles with it (system-updater is the same latent
      defect one stage later);
    * expect's 2003-vintage tclconfig/config.guess cannot recognise
      aarch64, so the native arm64 job aborted lfs-system with
      "cannot guess build type";
    * texlive tarballs nobody builds burned ~1h of GitHub's hard
      six-hour job cap on a host that resets every connection, and the
      server and arm64 x86_64 jobs were cancelled mid-build.
    """

    BRANDING = Path('blfs/20-branding.sh')
    UPDATER = Path('blfs/18-system-updater.sh')
    LFS_SYSTEM = Path('lfs/05b-build-lfs-system.sh')
    SOURCES = Path('packages/custom-sources.list')
    BOOK_SOURCES = Path('packages/stable/12.4/sources.list')

    # pango 1.56.4's meson floor for gobject-introspection-1.0.
    GI_FLOOR = (1, 83, 2)

    def _root_relaunch_guard(self, path, first_write):
        """Assert the script re-execs as root before it touches $LFS.

        The relaunch must not depend on `sudo -E`: the Ubuntu 26.04
        runner's sudo ignores it ("preserving the entire environment is
        not supported"), which strips $LFS and the flattened
        LFS_CONFIG_*/LFS_PROFILE_* env and drops the stage back to its
        compiled-in default (lg3d Nightly #45).  The whole environment is
        re-fed through `sudo env` instead.
        """
        content = path.read_text()
        guard = content.index('if [ "$EUID" -ne 0 ]; then')
        write = content.index(first_write)
        assert guard < write, (
            f'{path} must re-launch as root before writing into $LFS'
        )
        relaunch = content[guard:write]
        assert 'exec sudo env "${_sudo_env[@]}" "$0" "$@"' in relaunch
        assert 'env -0' in relaunch
        assert 'exec sudo -E' not in relaunch, (
            f'{path} must not rely on `sudo -E`; the Ubuntu 26.04 runner '
            'ignores it and the stage loses $LFS')

    def test_branding_stage_relaunches_as_root(self):
        self._root_relaunch_guard(
            self.BRANDING, 'mkdir -p "$LFS/usr/share/themes')

    def test_system_updater_stage_relaunches_as_root(self):
        self._root_relaunch_guard(self.UPDATER, 'mkdir -pv "$LFS/usr/bin"')

    def test_branding_hands_user_config_back_to_its_owner(self):
        """Running as root must not leave a root-owned ~/.config behind."""
        content = self.BRANDING.read_text()
        assert 'chown -R --reference="$LFS/home/lfsuser"' in content

    def test_expect_configure_pins_a_validated_build_triplet(self):
        content = self.LFS_SYSTEM.read_text()
        start = content.index('    expect)\n')
        end = content.index('    dejagnu)', start)
        block = content[start:end]

        assert '--build="$build_triplet"' in block
        # expect's config.sub is as fossilised as its config.guess and
        # rejects the common aarch64-pc-linux-gnu form, so the triplet
        # must be validated against it before configure ever sees it.
        assert 'sh tclconfig/config.sub "$build_triplet"' in block
        assert '-unknown-linux-gnu' in block

    def test_custom_sources_do_not_downgrade_gobject_introspection(self):
        """The effective gi version must satisfy pango's 1.83.2 floor.

        A custom pin overrides the book version, so a stale pin here is
        what aborted blfs-libs for all eight desktop profiles in #214.
        """
        pattern = r'gobject-introspection-(\d+\.\d+\.\d+)\.tar\.xz'
        book = re.findall(pattern, self.BOOK_SOURCES.read_text())
        custom = re.findall(pattern, self.SOURCES.read_text())

        assert book, 'the book list must carry gobject-introspection'
        effective = custom[-1] if custom else book[0]
        version = tuple(int(part) for part in effective.split('.'))
        assert version >= self.GI_FLOOR, (
            f'gobject-introspection {effective} is below the '
            f'{".".join(str(p) for p in self.GI_FLOOR)} floor pango requires'
        )


class TestNightlyLg3d45SudoEnvRelaunch:
    """Guardrails for the lg3d Nightly #45 build-kernel abort.

    Every stage that needs real root re-execs itself with sudo.  They used
    `exec sudo -E "$0" "$@"`, but the Ubuntu 26.04 runner's sudo refuses
    `-E` ("preserving the entire environment is not supported, '-E' is
    ignored"), so the relaunched root shell lost $LFS and every flattened
    LFS_CONFIG_*/LFS_PROFILE_* knob builder.py exported.  build-kernel then
    fell back to its compiled-in /mnt/lfs default and died with "Sources
    directory not found: /mnt/lfs/sources" even though the sources were
    downloaded under the real output dir.  The relaunch now re-feeds the
    whole current environment through `sudo env`, which never relies on
    sudo's env_reset whitelist.  The same latent defect sat in the four
    later root stages this build reaches (system-updater, branding,
    initramfs, bootloader), so all five are covered here.
    """

    STAGES = (
        Path('lfs/08-build-kernel.sh'),
        Path('blfs/18-system-updater.sh'),
        Path('blfs/20-branding.sh'),
        Path('final/12-create-initramfs.sh'),
        Path('final/13-create-bootloader.sh'),
    )

    @staticmethod
    def _relaunch_block(content):
        guard = content.index('if [ "$EUID" -ne 0 ]; then')
        end = content.index('\nfi', guard)
        return content[guard:end]

    def test_every_root_stage_relaunches_via_sudo_env(self):
        for path in self.STAGES:
            block = self._relaunch_block(path.read_text())
            assert 'exec sudo env "${_sudo_env[@]}" "$0" "$@"' in block, (
                f'{path} must re-exec through `sudo env` so the environment '
                'survives even when sudo ignores `-E`')
            assert 'env -0' in block, (
                f'{path} must capture the full environment with `env -0`')

    def test_no_root_stage_relies_on_sudo_dash_e(self):
        for path in self.STAGES:
            block = self._relaunch_block(path.read_text())
            assert 'exec sudo -E' not in block, (
                f'{path} still relaunches with `sudo -E`, which the Ubuntu '
                '26.04 runner ignores (lg3d Nightly #45)')

    def test_build_kernel_relaunch_precedes_sources_lookup(self):
        content = Path('lfs/08-build-kernel.sh').read_text()
        guard = content.index('if [ "$EUID" -ne 0 ]; then')
        sources = content.index('SOURCES_HOST="$LFS/sources"')
        assert guard < sources, (
            'build-kernel must re-launch as root (carrying $LFS) before it '
            'resolves SOURCES_HOST from $LFS')


class TestNightlyLg3d125BusyboxChrootAvx:
    """Guardrails for the lg3d Nightly #125 static-busybox AVX panic.

    Nightly #125 booted its live ISO under tools/qemu-boot-smoke.sh
    (-cpu qemu64, a baseline x86_64 with no AVX) and the kernel panicked:
    "traps: init[1] trap invalid opcode ... in busybox", then "Attempted
    to kill init! exitcode=0x00000004".  The faulting instruction was a
    VEX vmovd inside glibc's init_cpu_features, the code that runs
    unconditionally at the start of every static binary before main().

    Root cause: final/12 built busybox ON THE HOST and only forced
    -march=x86-64.  That flag recompiles busybox's own objects, but a
    static link also pulls in the host glibc-static's pre-compiled
    startup, and the Ubuntu 26.04 runner's libc.a compiles
    init_cpu_features with AVX.  CFLAGS can never fix a pre-compiled
    archive.  The target glibc lfs/05b built is baseline (its
    init_cpu_features uses SSE2 movd/movdqa), so the fix builds busybox
    INSIDE the $LFS chroot and adds a real binary-level guard that
    disassembles the startup chain and fails the build on a single VEX
    instruction.  The old tools/validate-busybox-avx-fix.sh only grepped
    source text for '-march=x86-64' and asserted "Baseline CFLAGS ensure
    NO AVX instructions" - a claim it never checked against a binary,
    which is exactly why #125 shipped.
    """

    INITRAMFS = Path('final/12-create-initramfs.sh')
    SMOKE = Path('tools/qemu-boot-smoke.sh')

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    @pytest.fixture(scope='class')
    def code(self):
        return self._code(self.INITRAMFS.read_text())

    def test_busybox_is_built_inside_the_chroot_not_on_the_host(self, code):
        """The make must run in $LFS so busybox links the target glibc."""
        heredoc = code.index('cat >"$LFS/build-busybox.sh"')
        make = code.index('make CFLAGS="${BUSYBOX_CFLAGS}"')
        chroot = code.index('chroot "$LFS"')
        assert heredoc < make, (
            'the busybox make must live inside the generated chroot script, '
            'not run directly on the host')
        assert '/bin/bash /build-busybox.sh' in code, (
            'final/12 must execute the busybox build script through '
            'chroot "$LFS" so it links the target\'s baseline glibc')
        assert heredoc < chroot, (
            'the chroot invocation must follow the script it executes')
        # The tarball is fetched on the host (the chroot has no network)
        # into $LFS/sources, which is /sources inside the chroot.
        assert 'wget' in code[:heredoc], (
            'the busybox tarball must be downloaded on the host, before '
            'the chroot build')
        assert '/sources/${BUSYBOX_TARBALL}' in code, (
            'the chroot build must read the tarball from /sources')

    def test_baseline_flags_are_arch_conditional(self, code):
        """-march=x86-64 is x86-only; a foreign target gcc must not get it."""
        cflags = code.index('BUSYBOX_CFLAGS="-march=x86-64')
        start = code.rindex('case "$TARGET_ARCH" in', 0, cflags)
        block = code[start:code.index('esac', start)]
        assert 'x86_64)' in block and '-march=x86-64' in block, (
            'x86_64 keeps the baseline -march=x86-64 -mtune=generic flags')
        other = block[block.index('*)'):]
        assert '-march' not in other, (
            'a non-x86 target must not be handed an x86 -march flag')
        assert 'CONFIG_STATIC=y' in code, (
            'busybox must be statically linked (the initramfs has no libc)')

    def test_real_binary_avx_guard_scans_the_startup_chain(self, code):
        """The guard disassembles the startup and fails on any VEX insn."""
        fn = code[code.index('assert_no_startup_avx() {'):]
        fn = fn[:fn.index('\n}\n')]
        assert 'objdump -d' in fn, (
            'the guard must disassemble a real binary, not grep source text')
        for sym in ('_start', '__libc_start_main', 'init_cpu_features'):
            assert sym in fn, (
                f'the guard must isolate the unconditional startup symbol '
                f'{sym}, not just one that a compiler may inline away')
        assert "'^v[a-z]'" in fn, (
            'the guard must reject VEX/AVX mnemonics (every v-prefixed insn)')
        assert '%ymm' in fn and '%zmm' in fn, (
            'the guard must reject AVX-only ymm/zmm registers')
        assert 'return 1' in fn, (
            'the guard must fail, not warn, when the startup carries AVX')
        assert 'x86_64' in fn, (
            'the guard is x86_64-only (host objdump cannot read a foreign '
            'target, and non-x86 glibc has no AVX startup)')

    def test_guard_runs_on_the_unstripped_binary_before_it_ships(self, code):
        """busybox's make strips busybox; the guard needs the symbols."""
        assert 'busybox_unstripped' in code, (
            'the chroot build must expose busybox_unstripped, whose symbol '
            'table the guard needs to isolate the startup functions')
        guard_call = code.index(
            'assert_no_startup_avx "$BUSYBOX_UNSTRIPPED_BIN"')
        install = code.index(
            'cp -v "$BUSYBOX_BUILT_BIN" "$INITRAMFS_DIR/bin/busybox"')
        assert guard_call < install, (
            'the AVX guard must run before busybox ships into the initramfs')
        after = code[guard_call:guard_call + 400]
        assert 'exit 1' in after, (
            'a failed AVX guard must abort the stage, not continue')

    def test_qemu_smoke_gate_keeps_the_baseline_cpu(self):
        """The gate that caught #125 must stay on -cpu qemu64 (no AVX)."""
        smoke = self._code(self.SMOKE.read_text())
        assert '-cpu qemu64' in smoke, (
            'the boot smoke test must keep the baseline -cpu qemu64 model')
        assert '-cpu max' not in smoke, (
            '-cpu max re-exposes AVX and would mask the #125 regression '
            'again, so it must never return to the smoke command')


class TestLookingGlass1InitramfsDiagnosable:
    """Guardrails for the Project Looking Glass Builds #1 initramfs failure.

    Run #1 (2026-11-28, job build-profiles lg3d/sysvinit/x86_64/bios) died in
    the initramfs stage after 1h48m23s with the whole diagnostic being:

        [ERROR] Failed to build busybox inside the chroot
        [ERROR] Check that gcc, make, tar and bzip2 are installed in ...

    because both make invocations in the generated chroot script ended in
    `>/dev/null 2>&1`.  The same leg failed identically on 2026-11-26, and the
    2026-11-27 run reported "success" only because build-profiles was skipped,
    so the chroot build introduced for Nightly #125 has never succeeded and
    nobody could tell why.  Four defects are pinned here.

    Measured against the real lg3d rootfs (unsquashfs of the 20261125 live
    ISO, chrooted in a user namespace): gcc 15.2.0, GNU Make 4.4.1, tar 1.35,
    bzip2 1.0.8, /usr/bin/env, nproc and bash are all present, and
    `gcc -march=x86-64 -mtune=generic -O2 -static` compiles and links a static
    binary in 0.067 s that runs - with $LFS/dev EMPTY and no /proc.  So the
    missing-tool guess in the old message was wrong, and that same probe
    measured the target's default dialect as __STDC_VERSION__ 202311L (C23).
    """

    INITRAMFS = Path('final/12-create-initramfs.sh')

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    @pytest.fixture(scope='class')
    def code(self):
        return self._code(self.INITRAMFS.read_text())

    @staticmethod
    def _slice(code, start_marker, end_marker):
        start = code.index(start_marker)
        return code[start:code.index(end_marker, start)]

    def test_the_in_chroot_build_output_is_captured_not_discarded(self, code):
        """A discarded make log is why two nightlies were undiagnosable."""
        heredoc = self._slice(
            code, 'cat >"$LFS/build-busybox.sh" <<\'BUILDEOF\'',
            '\nBUILDEOF\n')
        make_lines = [line for line in heredoc.splitlines()
                      if line.strip().startswith('make')]
        assert make_lines, 'the chroot script must still drive make'
        for line in make_lines:
            assert '/dev/null' not in line, (
                'a make whose output is thrown away cannot be diagnosed: '
                f'{line.strip()}')
        assert 'BUSYBOX_BUILD_LOG="$LFS/logs/busybox-build.log"' in code, (
            'the build must land in $LFS/logs, which the workflow already '
            'uploads as release-logs-* on failure')
        assert '/bin/bash /build-busybox.sh >"$logfile" 2>&1' in code, (
            'the chroot invocation must redirect into the captured log')
        assert 'tail -n 60 "$logfile" >&2' in code, (
            'the tail must reach the stage log so build.log alone names the '
            'error, without downloading an artifact')

    def test_the_chroot_names_a_missing_tool_instead_of_guessing(self, code):
        """The old message guessed; the script must check and name it."""
        heredoc = self._slice(
            code, 'cat >"$LFS/build-busybox.sh" <<\'BUILDEOF\'',
            '\nBUILDEOF\n')
        assert 'for tool in bash bzip2 cp gcc make sed tar; do' in heredoc
        assert 'command -v "$tool"' in heredoc, (
            'the pre-flight must resolve each tool through PATH')
        assert 'is not installed inside the chroot' in heredoc, (
            'the failure must name the missing tool, not list four suspects')
        assert 'Check that gcc, make, tar and bzip2 are installed' not in code, (
            'the guess that sent two nightlies down the wrong path must go')

    def test_the_chroot_build_mounts_the_virtual_filesystems(self, code):
        """final/12 was the only compiling stage that chrooted bare.

        The base prefix cache is packed with --exclude=./dev, so a
        cache-restored $LFS/dev is EMPTY and bash answers the build script's
        redirects by creating a REGULAR file at $LFS/dev/null, which then
        ships inside the rootfs (reproduced locally in a namespace chroot).
        """
        fn = self._slice(code, 'mount_busybox_chroot_fs() {', '\n}\n')
        assert 'mount --bind /dev "$LFS/$mp"' in fn
        assert 'mount -t proc proc "$LFS/$mp"' in fn
        assert 'mount -t sysfs sysfs "$LFS/$mp"' in fn
        assert 'mount -t tmpfs tmpfs "$LFS/$mp"' in fn
        assert 'mount -t devpts devpts "$LFS/dev/pts"' in fn
        assert 'trap umount_busybox_chroot_fs EXIT' in code, (
            'the stage must tear its own mounts down on every exit path')
        mount_call = code.index('\nmount_busybox_chroot_fs\n')
        assert mount_call < code.index('chroot "$LFS"'), (
            'the virtual filesystems must be up before the chroot runs')
        assert 'BUSYBOX_MOUNTED+=("$LFS/$mp")' in fn, (
            'only what this stage mounted may be unmounted: a mount it '
            'inherited from another stage must survive')

    def test_a_refused_mount_warns_and_never_aborts_the_stage(self, code):
        """`set -e` plus a bare mount call turned a missing /dev into a dead
        stage - measured locally as exit 32 with zero diagnostics."""
        fn = self._slice(code, 'mount_busybox_chroot_fs() {', '\n}\n')
        mount_lines = [line for line in fn.splitlines()
                       if line.strip().startswith(('dev)', 'proc)', 'sys)',
                                                   'run)'))
                       or 'mount -t devpts' in line]
        assert len(mount_lines) == 5, f'unexpected mounts: {mount_lines}'
        for line in mount_lines:
            assert line.rstrip().endswith(';;') or line.rstrip().endswith(
                'true'), f'unbounded mount under set -e: {line.strip()}'
            assert '|| true' in line, (
                f'a refused mount must warn, never abort: {line.strip()}')
        assert 'the build continues without it' in fn, (
            'the operator must be told which mount was refused')

    def test_the_chroot_build_makes_one_attempt_with_the_pinned_cflags(self, code):
        """No speculative CFLAGS: the `-std=gnu17` retry this pins the absence
        of rested on a theory that was then measured, and the theory is false.

        busybox 1.36.1, configured exactly as this stage configures it
        (defconfig, CONFIG_STATIC=y, the four TC/TUNCTL applets off), was built
        on this host with gcc 16.2.1 in its default dialect -- which is C23,
        `__STDC_VERSION__ 202311L`, a newer and stricter compiler than the
        target's 15.2.0.  Result: 605 object files, zero compile errors, 19 s
        on 8 cores.  Re-running with `-std=gnu17` added produced the identical
        single failure, and that failure is the link step (`cannot find -lm` /
        `-lresolv`) because the host has no glibc-static; the target rootfs
        carries libc.a, libm.a, libmvec.a and libresolv.a.

        So the retry could never have repaired anything.  It could only have
        masked the real error, and it had a hazard of its own: if the first
        attempt ever failed transiently -- a parallel-make race, which
        AGENTS.md warns about explicitly -- the retry would have shipped a
        busybox built with CFLAGS nobody pinned, straight into the AVX guard.
        What the 2026-11-28 failure actually was remains unestablished, and
        the captured log is the instrument that settles it next run.
        """
        attempt = 'run_busybox_chroot_build "$BUSYBOX_CFLAGS" ' \
                  '"$BUSYBOX_BUILD_LOG"'
        assert attempt in code, (
            'the stage must build busybox once, with the pinned CFLAGS')
        executable = [line for line in code.splitlines()
                      if line.strip() and not line.strip().startswith('#')]
        calls = [line for line in executable
                 if 'run_busybox_chroot_build "$BUSYBOX_CFLAGS' in line]
        assert len(calls) == 1, (
            f'expected exactly one build attempt with the pinned CFLAGS, '
            f'got {len(calls)}: a second one rebuilds busybox with flags '
            f'nobody pinned')
        for line in executable:
            assert '-std=gnu17' not in line, (
                f'a speculative dialect override is back, measured to change '
                f'nothing and to hide the real error: {line.strip()}')
            assert 'BUSYBOX_RETRY_LOG' not in line, (
                f'the retry log variable outlived the retry it belonged to: '
                f'{line.strip()}')
        build = code.index(attempt)
        assert 'assert_no_startup_avx "$BUSYBOX_UNSTRIPPED_BIN"' in code[
            build:], (
            'the Nightly #125 AVX guard must still judge the built binary')
        assert 'log_error "Failed to build busybox inside the chroot"' in code[
            build:], 'a failed build must still be reported and abort'

    def test_wget_cannot_own_the_stage_for_hours(self, code):
        """wget's defaults are 20 tries with 900 s timeouts, and `wget -q`
        hides every retry: the stage burned 1h48m23s (2026-11-28) and
        1h48m40s (2026-11-26) with no line saying where the time went."""
        assert 'wget -q --tries=5 --timeout=120 --waitretry=10' in code
        assert '_dl_start="$(date +%s)"' in code, (
            'the download phase must be timed separately from the build')
        assert 'busybox source downloaded in $((_dl_end - _dl_start)) s' in code
        assert 'bzip2 -t "$SOURCES_HOST/$BUSYBOX_TARBALL"' in code, (
            '`wget -O` creates the file before it knows whether the body is '
            'an archive, so an HTML error page passes a [ -f ] check and only '
            'reappears as an opaque tar failure inside the chroot')
        for marker in ('wget gave up after', 'not a complete bzip2 archive'):
            assert marker in code, f'the {marker!r} diagnostic is missing'
        assert code.count('rm -f "$SOURCES_HOST/$BUSYBOX_TARBALL"') >= 2, (
            'a truncated download must be removed so the next run re-fetches '
            'instead of tripping the same integrity check')


class TestNightly215StageGuardrails:
    """Guardrails for the Nightly #215 all-profile failure classes.

    Run #215 confirmed the #214 fixes held - branding and system-updater
    both re-launched as root and completed - and uncovered two new
    defects further down the pipeline:

    * eight desktop profiles aborted blfs-libs on libevdev.  Its
      meson_options.txt defaults 'tests' and 'documentation' to
      'enabled' and resolves both with `required: get_option(...)`, so
      setup aborted with 'Dependency "check" not found' instead of
      degrading: check is an LFS temp-tools package no BLFS stage
      rebuilds and doxygen is deliberately never installed;
    * the server profile reached the bootloader stage, which chroots
      into $LFS without ever re-launching as root.  chroot died with
      "Operation not permitted", the `|| echo` swallowed it, and
      /boot/grub was therefore never created, so writing grub.cfg
      aborted the stage.
    """

    LIBS = Path('blfs/08a-build-blfs-libs.sh')
    BOOTLOADER = Path('final/13-create-bootloader.sh')

    @pytest.fixture(scope='class')
    def libs(self):
        return self.LIBS.read_text()

    @staticmethod
    def _opts(libs, mode, pkg):
        """Return everything a run_build call passes after the package."""
        match = re.search(
            rf'^run_build {mode} {re.escape(pkg)}(.*)$', libs, re.MULTILINE)
        assert match, f'{pkg} is not built by run_build {mode} in 08a'
        return match.group(1)

    def test_libevdev_disables_its_default_enabled_features(self, libs):
        """Both are `type: feature` defaulting to 'enabled', so they take
        'disabled' - and both are resolved with required: get_option()."""
        opts = self._opts(libs, 'required', 'libevdev')
        assert '-Dtests=disabled' in opts, (
            'libevdev tests must be disabled: check is an LFS temp-tools '
            'package that no BLFS stage rebuilds (Nightly #215)')
        assert '-Ddocumentation=disabled' in opts, (
            'libevdev documentation must be disabled: it hard-requires '
            'doxygen, which this builder never installs')

    def test_libwacom_disables_tests_like_the_book_does(self, libs):
        """The BLFS general/libwacom page passes -D tests=disabled."""
        opts = self._opts(libs, 'optional', 'libwacom')
        assert '-Dtests=disabled' in opts, (
            'libwacom has the same default-enabled tests feature as '
            'libevdev; the book disables it')

    def test_libinput_disables_the_deps_no_stage_provides(self, libs):
        """libinput's options are `type: boolean`, so they take 'false'.

        mtdev is built by no stage at all and debug-gui hard-requires
        GTK 3/4, which only arrives with the desktop stages - both are
        declared with no `required: false`, so leaving them at their
        default true aborts meson setup the moment libevdev resolves.
        """
        opts = self._opts(libs, 'required', 'libinput')
        for flag in ('-Dmtdev=false', '-Ddebug-gui=false', '-Dtests=false'):
            assert flag in opts, (
                f'libinput must pass {flag}; the boolean defaults to true '
                f'and the dependency is unavailable at blfs-libs time')

    def test_libinput_follows_whether_libwacom_installed(self, libs):
        """libwacom is optional but libinput hard-requires it if enabled.

        A literal -Dlibwacom=true would abort a required package over an
        optional tablet-support extra, so the flag must be derived from
        is_installed and evaluated after libwacom was attempted.
        """
        opts = self._opts(libs, 'required', 'libinput')
        assert '"$libinput_wacom"' in opts, (
            'libinput must take its libwacom flag from the probe variable')
        assert '-Dlibwacom=' not in opts, (
            'the libwacom flag must not be hard-coded on the run_build line')

        probe = libs.index('if is_installed libwacom; then')
        call = libs.index('run_build required libinput')
        attempted = libs.index('run_build optional libwacom')
        assert attempted < probe < call, (
            'the libwacom probe must run after libwacom was attempted and '
            'before libinput is configured')

    def test_bootloader_stage_relaunches_as_root(self):
        """chroot and the bind mounts both need real root privileges.

        The relaunch re-feeds the environment through `sudo env` rather
        than `sudo -E`, which the Ubuntu 26.04 runner's sudo ignores
        (lg3d Nightly #45).
        """
        content = self.BOOTLOADER.read_text()
        guard = content.index('if [ "$EUID" -ne 0 ]; then')
        relaunch = content[guard:content.index('mount --bind /dev')]
        assert 'exec sudo env "${_sudo_env[@]}" "$0" "$@"' in relaunch
        assert 'env -0' in relaunch
        assert 'exec sudo -E' not in relaunch
        for op in ('mount --bind /dev', 'chroot "$LFS"'):
            assert guard < content.index(op), (
                f'final/13-create-bootloader.sh must re-launch as root '
                f'before "{op}" (Nightly #215)')

    def test_bootloader_creates_boot_grub_before_writing_config(self):
        """grub-install is skipped whenever no target disk can be probed,
        which is always true in CI, so nothing else creates /boot/grub."""
        content = self.BOOTLOADER.read_text()
        mkdir = content.index('mkdir -p "$LFS/boot/grub"')
        # Match the redirect target, not the operator: shfmt -s rewrites the
        # continuation-line redirect as >"$LFS/..." with no intervening space.
        write = content.index('"$LFS/boot/grub/grub.cfg"')
        assert mkdir < write, (
            'the grub.cfg redirect needs its parent directory to exist')


class TestAudioStudioStageGuardrails:
    """Guardrails for the audio production stage (blfs/27-audio-studio.sh).

    The stage builds the LV2 host stack and NeuralRack v0.4.1 for the
    audio-cli / audio-studio profiles.  NeuralRack has no BLFS book
    page, so its tarball must come from the upstream release asset
    (the generic GitHub refs/tags archive lacks the git submodules and
    cannot build) and every archive must be sha256-verified before
    extraction.
    """

    SCRIPT = Path('blfs/27-audio-studio.sh')
    SOURCES = Path('packages/custom-sources.list')

    @pytest.fixture(scope='class')
    def content(self):
        return self.SCRIPT.read_text()

    def test_script_exists_and_is_strict(self, content):
        assert self.SCRIPT.exists(), "27-audio-studio.sh stage must exist"
        assert 'set -euo pipefail' in content

    def test_non_audio_profile_skips_stage(self, tmp_path):
        """A manual --resume-from must not poison other profiles."""
        env = dict(os.environ)
        env['LFS'] = str(tmp_path)
        env['PROFILE'] = 'xfce'
        result = subprocess.run(['bash', str(self.SCRIPT)],
                                capture_output=True, text=True, env=env)
        assert result.returncode == 0, result.stderr
        assert 'stage skipped' in result.stdout

    def test_stage_refuses_to_run_without_chroot(self, tmp_path):
        """Audio profiles must fail loudly on a broken build tree."""
        env = dict(os.environ)
        env['LFS'] = str(tmp_path)
        env['PROFILE'] = 'audio-studio'
        result = subprocess.run(['bash', str(self.SCRIPT)],
                                capture_output=True, text=True, env=env)
        assert result.returncode != 0

    def test_checksums_pinned_and_verified_before_extract(self, content):
        """Every archive is sha256-verified before tar touches it."""
        for sha in (
            # NeuralRack v0.4.1 release -src tarball
            '82b88d2aa20155d7522b7eea030b5e888eb1ca5559af47be9a4870fa5d6226f7',
            # lv2-1.18.10
            '78c51bcf21b54e58bb6329accbb4dae03b2ed79b520f9a01e734bd9de530953f',
            # lilv-0.26.4
            '1c8b5fcb78718173e67d76e51ad423f5113a9ff68463f2566195ae46396089e3',
        ):
            assert sha in content, f"missing pinned checksum {sha}"
        assert 'sha256sum -c' in content
        assert content.index('sha256sum -c') < content.index('tar -xf'), \
            "checksums must be verified before extraction"
        assert 'refusing to build' in content

    def test_neuralrack_source_is_release_asset_not_refs_archive(self):
        """The refs/tags archive lacks git submodules and downloads
        under a generic filename; only the -src release asset works."""
        sources = self.SOURCES.read_text()
        content = self.SCRIPT.read_text()
        assert 'archive/refs/tags' not in content
        assert 'NeuralRack/archive/refs' not in sources
        assert ('https://github.com/brummer10/NeuralRack/releases/'
                'download/v0.4.1/NeuralRack-v0.4.1-src.tar.xz') in sources

    def test_audio_sources_are_listed(self):
        sources = self.SOURCES.read_text()
        for tarball in ('lv2-1.18.10.tar.xz', 'lilv-0.26.4.tar.xz',
                        'serd-0.32.4.tar.xz', 'sord-0.16.18.tar.xz',
                        'sratom-0.6.18.tar.xz', 'zix-0.4.2.tar.xz',
                        'libsndfile-1.2.2.tar.xz'):
            assert tarball in sources, f"{tarball} missing from sources"

    def test_plugin_packs_gated_on_audio_plugins_token(self, content):
        """Phases 4-5 run only when the profile carries the
        audio-plugins token, so audio-cli stays a console stack."""
        assert 'has_pkg()' in content, "has_pkg token gate helper missing"
        gated = content[content.index('Phase 4: LV2 plugin packs'):]
        assert 'if has_pkg audio-plugins; then' in gated
        assert 'build_lsp_plugins' in gated
        assert 'build_dragonfly_reverb' in gated
        assert 'Skipping plugin packs' in gated

    def test_plugin_checksums_pinned(self, content):
        for sha in (
            # lsp-plugins-src-1.2.35 release asset
            '2c95ec7bb219d561ea3db36051b6c732133bcd76426fb836b1dd850dc4b5bb6c',
            # dragonfly-reverb-3.2.10-src release asset
            '18af55a9592c9f50c4d5f86c9d5159132735d9ba53d49e9cfe7169b3109f7743',
        ):
            assert sha in content, f"missing pinned checksum {sha}"

    def test_plugin_sources_listed_exactly_once(self):
        """Both plugin packs need their -src release asset; the generic
        refs/tags archive lacks the bundled sub-projects/DPF framework."""
        listed = [line.strip().rsplit('/', 1)[-1]
                  for line in self.SOURCES.read_text().splitlines()
                  if line.strip().startswith('http')]
        for archive in ('lsp-plugins-src-1.2.35.tar.gz',
                        'dragonfly-reverb-3.2.10-src.tar.xz'):
            assert listed.count(archive) == 1, \
                f"{archive} listed {listed.count(archive)} times"

    def test_plugin_bundles_install_into_lv2_dir(self, content):
        """Dragonfly ships no install target; the stage must hand-copy
        its bundles so lilv can discover them next to lsp-*.lv2."""
        assert '/usr/lib/lv2' in content
        assert 'cp -r bin/*.lv2 /usr/lib/lv2/' in content

    def test_ardour_checksums_pinned(self, content):
        """Ardour's non-book dependencies are sha256-pinned like the
        other upstream tarballs; the book packages (fftw, boost, *mm)
        come from the official wget-list and carry the book checksums."""
        for sha in (
            # liblo-0.36
            'c08d14832e8dcf8f06840405824a4f9611a0cb3daed0198946326c740941c8b6',
            # vamp-plugin-sdk-v2.10
            'b552bc91817294c7f90ea07d70938642ebf15d5e3bafc81cf7d55efab9995399',
            # rubberband-4.0.0
            'af050313ee63bc18b35b2e064e5dce05b276aaf6d1aa2b8a82ced1fe2f8028e9',
        ):
            assert sha in content, f"missing pinned checksum {sha}"

    def test_ardour_sources_are_listed_exactly_once(self):
        """liblo/vamp-plugin-sdk/rubberband have no BLFS book page;
        their pinned releases must sit in custom-sources.list exactly
        once (duplicate filenames collide on the download key)."""
        listed = [line.strip().rsplit('/', 1)[-1]
                  for line in self.SOURCES.read_text().splitlines()
                  if line.strip().startswith('http')]
        for archive in ('liblo-0.36.tar.gz',
                        'vamp-plugin-sdk-v2.10.tar.gz',
                        'rubberband-4.0.0.tar.bz2'):
            assert listed.count(archive) == 1, \
                f"{archive} listed {listed.count(archive)} times"

    def test_ardour_source_is_a_pinned_tag_clone(self, content):
        """GitHub tag archives of Ardour/ardour are placeholder stubs
        (README-GITHUB.txt says so) and git.ardour.org archives need a
        login, so the tree must come from a pinned shallow tag clone
        whose revision is baked into libs/ardour/revision.cc (the LFS
        chroot ships no git for waf's git-describe)."""
        assert 'git clone --quiet --depth 1 --branch "$ARDOUR_TAG"' in content
        assert 'https://git.ardour.org/ardour/ardour.git' in content
        assert 'ARDOUR_TAG=9.8' in content
        assert 'describe --tags' in content
        assert 'libs/ardour/revision.cc' in content

    def test_ardour_stack_gated_on_audio_plugins_token(self, content):
        """Phases 5-6 run only on audio-studio; audio-cli stays a
        console stack and must not drag in the GUI dependency chain."""
        gated = content[content.index('Phase 5: Ardour dependency stack'):]
        assert 'if has_pkg audio-plugins; then' in gated
        for fn in ('build_fftw', 'build_boost', 'mm_build gtkmm',
                   'build_liblo', 'build_vamp_plugin_sdk',
                   'build_rubberband', 'build_ardour'):
            assert fn in gated, f"{fn} missing from the token-gated phases"
        assert 'Skipping Ardour dependency stack' in gated
        assert 'Skipping Ardour' in gated

    def test_realtime_limits_installed(self, content):
        """PipeWire gains realtime via RLIMIT once the audio group has
        rtprio/memlock; the tuning must always run (ungated phase)."""
        assert '/etc/security/limits.d/audio.conf' in content
        assert '@audio   -   rtprio     99' in content
        assert '@audio   -   memlock    unlimited' in content
        assert 'groupadd -f audio' in content

    def test_audio_studio_kernel_is_preempt_rt(self):
        """The audio-studio promise requires the PREEMPT_RT kernel;
        the preemption model is exclusive, so the voluntary model must
        be absent, and live-ISO boot options must survive."""
        kernel = Path(__file__).parent.parent / 'config/kernel-config-audio-studio'
        kernel = kernel.read_text()
        assert 'CONFIG_PREEMPT_RT=y' in kernel
        assert 'CONFIG_EXPERT=y' in kernel
        assert 'CONFIG_PREEMPT_VOLUNTARY' not in kernel
        for option in ('CONFIG_ISO9660_FS=y', 'CONFIG_SQUASHFS=y',
                       'CONFIG_BLK_DEV_LOOP=y'):
            assert option in kernel

    def test_shellcheck_clean(self, content):
        import re
        try:
            subprocess.run(['shellcheck', '--version'],
                           capture_output=True, check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            pytest.skip("shellcheck not installed")
        result = subprocess.run(['shellcheck', str(self.SCRIPT)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stdout

        inner_re = re.compile(
            r"cat <<'INNEREOF' \| run_privileged tee.*?\n(.*?)^INNEREOF$",
            re.DOTALL | re.MULTILINE)
        match = inner_re.search(content)
        assert match, "27-audio-studio.sh has no INNEREOF heredoc"
        with tempfile.NamedTemporaryFile(
                mode='w', suffix='.sh', delete=False) as tmp:
            tmp.write(match.group(1))
            tmp_path = tmp.name
        try:
            result = subprocess.run(['shellcheck', tmp_path],
                                    capture_output=True, text=True)
            assert result.returncode == 0, \
                f"shellcheck failed on inner payload:\n{result.stdout}"
        finally:
            os.unlink(tmp_path)


class TestLuksJsonCPolicyFloor:
    """Guardrail for the luks-encryption stage's json-c cmake policy floor.

    Nightly lg3d #58 aborted the luks-encryption stage at json-c with
    "CMake Error at apps/CMakeLists.txt:2 (cmake_minimum_required):
    Compatibility with CMake < 3.5 has been removed".  json-c's root
    CMakeLists declares a modern 3.9...3.12 floor, but its apps
    subdirectory still declares VERSION 2.8, which the book's cmake 4.1
    refuses to configure.  json-c is cryptsetup's LUKS2 metadata backend
    and the first package this stage builds, so the abort left the whole
    storage-encryption toolchain unbuilt.  The fix is the same
    CMAKE_POLICY_VERSION_MINIMUM=3.5 floor 08a, 09c and blfs/29 already
    pass to their aged cmake projects.
    """

    SCRIPT = Path('blfs/21-luks-encryption.sh')

    @pytest.fixture(scope='class')
    def content(self):
        return self.SCRIPT.read_text()

    @staticmethod
    def _fn(content, name):
        body = content.split(f'{name}() {{', 1)[1]
        return body.split('\n}\n', 1)[0]

    @classmethod
    def _inner(cls, content):
        match = re.search(
            r"cat <<'INNEREOF' \| run_privileged tee.*?\n(.*?)^INNEREOF$",
            content, re.DOTALL | re.MULTILINE)
        assert match, 'blfs/21 has no INNEREOF chroot payload'
        return match.group(1)

    def test_json_c_raises_the_cmake_policy_floor(self, content):
        body = self._fn(self._inner(content), 'build_commands_json_c')
        assert '-D CMAKE_POLICY_VERSION_MINIMUM=3.5' in body, (
            'json-c\'s apps/CMakeLists.txt declares VERSION 2.8, which '
            'cmake 4.1 refuses to configure without the policy floor '
            '(nightly lg3d #58)')
        assert '-D BUILD_SHARED_LIBS=ON' in body, \
            'cryptsetup links a shared libjson-c'


class TestLuksCryptsetupAsciidoc:
    """Guardrail for the luks-encryption stage's cryptsetup man-page flag.

    Nightly lg3d #60 aborted the luks-encryption stage at cryptsetup with
    "checking for asciidoctor... no" /
    "configure: error: Building man pages requires asciidoctor installed.".
    cryptsetup's configure.ac defaults enable_asciidoc to yes and
    AC_MSG_ERRORs when asciidoctor is absent; the offline CI chroot builds
    no asciidoctor.  cryptsetup is the LUKS frontend and a required package
    in this stage, so the abort left the storage-encryption toolchain
    unbuilt.  The fix is --disable-asciidoc: man pages are not part of the
    LUKS unlock path (the initramfs only needs the cryptsetup binary), so
    man-page generation is turned off rather than pulling in a Ruby
    toolchain.
    """

    SCRIPT = Path('blfs/21-luks-encryption.sh')

    @pytest.fixture(scope='class')
    def content(self):
        return self.SCRIPT.read_text()

    @staticmethod
    def _fn(content, name):
        body = content.split(f'{name}() {{', 1)[1]
        return body.split('\n}\n', 1)[0]

    @classmethod
    def _inner(cls, content):
        match = re.search(
            r"cat <<'INNEREOF' \| run_privileged tee.*?\n(.*?)^INNEREOF$",
            content, re.DOTALL | re.MULTILINE)
        assert match, 'blfs/21 has no INNEREOF chroot payload'
        return match.group(1)

    def test_cryptsetup_disables_asciidoc_man_pages(self, content):
        body = self._fn(self._inner(content), 'build_commands_cryptsetup')
        assert '--disable-asciidoc' in body, (
            'cryptsetup configure.ac errors ("Building man pages requires '
            'asciidoctor installed.") without --disable-asciidoc in the '
            'offline chroot (nightly lg3d #60)')
        assert '--with-crypto_backend=openssl' in body, \
            'cryptsetup must keep its openssl backend'
        assert '--disable-ssh-token' in body, \
            'the ssh-token helper would pull in libssh'


class TestLuksLibaioPrerequisite:
    """Guardrail for the luks-encryption stage building libaio before LVM2.

    ARM64 XFCE Build #96 aborted the luks-encryption stage at LVM2 with
    "device/bcache.c:29:10: fatal error: libaio.h: No such file or
    directory" / "[ERROR] Required package lvm2 failed - aborting stage".
    LVM2's device/bcache.c includes <libaio.h> and there is no configure
    flag to build LVM2 without it, so libaio is a hard prerequisite.
    blfs/08a builds libaio only as `run_build optional`, so a profile whose
    optional libaio did not land (the arm64 cross-compile leg) reaches this
    stage with no libaio.h.  The stage must own the dependency: build libaio
    as `required` before lvm2, with an is_installed probe that reuses
    blfs/08a's copy when it already installed one.
    """

    SCRIPT = Path('blfs/21-luks-encryption.sh')

    @pytest.fixture(scope='class')
    def content(self):
        return self.SCRIPT.read_text()

    @staticmethod
    def _fn(content, name):
        body = content.split(f'{name}() {{', 1)[1]
        return body.split('\n}\n', 1)[0]

    @classmethod
    def _inner(cls, content):
        match = re.search(
            r"cat <<'INNEREOF' \| run_privileged tee.*?\n(.*?)^INNEREOF$",
            content, re.DOTALL | re.MULTILINE)
        assert match, 'blfs/21 has no INNEREOF chroot payload'
        return match.group(1)

    def test_libaio_is_built_before_lvm2(self, content):
        inner = self._inner(content)
        # The build function must exist and compile/install libaio.
        body = self._fn(inner, 'build_commands_libaio')
        assert 'make install' in body, \
            'libaio must be installed so LVM2 finds libaio.h'
        # libaio must be scheduled required, and strictly before lvm2.
        libaio_at = inner.index('run_build required libaio')
        lvm2_at = inner.index('run_build required lvm2')
        assert libaio_at < lvm2_at, (
            'libaio must be built before LVM2 or device/bcache.c aborts '
            'with "libaio.h: No such file or directory" (ARM64 Build #96)')

    def test_is_installed_reuses_blfs08a_libaio(self, content):
        """The probe must key on the header LVM2 actually includes, so a
        libaio blfs/08a already installed is reused, not rebuilt."""
        inner = self._inner(content)
        fn = self._fn(inner, 'is_installed')
        assert 'libaio)' in fn, \
            'is_installed has no libaio case; blfs/08a copy is never reused'
        assert '/usr/include/libaio.h' in fn, (
            'the probe must test libaio.h (the header LVM2 includes), not '
            'just the shared object')


class TestLuksMdadmGccCompatibility:
    """Keep mdadm's intentional IMSM signatures buildable with current GCC."""

    SCRIPT = Path('blfs/21-luks-encryption.sh')

    @pytest.fixture
    def content(self):
        return self.SCRIPT.read_text()

    @staticmethod
    def _inner(content):
        match = re.search(
            r"cat <<'INNEREOF' \| run_privileged tee.*?\n(.*?)^INNEREOF$",
            content, re.DOTALL | re.MULTILINE)
        assert match, 'blfs/21 has no INNEREOF chroot payload'
        return match.group(1)

    def test_mdadm_demotes_only_gcc_string_initialization_warning(self,
                                                                  content):
        inner = self._inner(content)
        body = inner.split('build_commands_mdadm() {', 1)[1]
        body = body.split('\n}\n', 1)[0]
        assert "gcc --help=warnings" in body, (
            'check whether GCC recognizes the warning before passing its '
            'option, since older GCC treats unknown warning options as errors')
        assert ("grep -F -- '-Wunterminated-string-initialization' "
                ">/dev/null") in body
        assert 'mdadm_cc="$mdadm_cc -Wno-error=unterminated-string-initialization"' \
            in body, (
                'mdadm 4.4 fails with GCC when this warning is promoted by '
                '-Werror; demote only this intentional fixed-width signature')
        assert 'make -j"$JOBS" CC="$mdadm_cc"' in body
        assert 'CFLAGS=' not in body, (
            'do not replace mdadm compiler flags, which include hardening')


class TestCustomSourcesGuardrails:
    """Guardrails against version collisions in custom-sources.list.

    Nightly #173 (full/sysvinit/x86_64) died in the chapter 8 udev
    case: the list carried three systemd entries (256.20, 221, 257.8).
    Each entry downloads under a distinct filename, and find_archive
    returns the first glob-order match, so the udev case (written for
    the LFS 12.4 systemd-257.8 layout) deterministically ran against
    the 2015 systemd-221 tree and died at
    rules.d/50-udev-default.rules.in.
    """

    SOURCES = Path('packages/custom-sources.list')

    def _systemd_tarballs(self):
        entries = []
        for line in self.SOURCES.read_text().splitlines():
            line = line.strip()
            if not line.startswith('http'):
                continue
            name = line.rsplit('/', 1)[-1]
            # systemd-<digit>... tarballs only; this keeps the
            # systemd-man-pages-* helper archive out of the check.
            if name.startswith('systemd-') and name[8:9].isdigit():
                entries.append(line)
        return entries

    def test_systemd_tarball_is_never_listed_twice(self):
        """Two systemd releases in this file resurrect nightly #173.

        The official wget-list builder.py fetches already carries the
        book release, so no pin here is the normal state; what has to
        stay impossible is a second, conflicting one overriding it.
        """
        entries = self._systemd_tarballs()
        assert len(entries) <= 1, \
            f"conflicting systemd sources (glob order picks the " \
            f"oldest tree): {entries}"

    def test_official_wget_list_is_not_pasted_into_the_overrides(self):
        """This file overrides the official lists; it must not restate them.

        builder.py fetches the LFS and BLFS wget-lists from the
        'repositories' URLs, then applies this file on top with a
        last-line-wins rule keyed by source_key().  A pasted copy of an
        official list therefore silently overrides every curated pin
        above it for the same package.  The downloads/12.4 flavour that
        used to sit here named ftpmirror.gnu.org for all 30 GNU tarballs
        while the view/stable list builder.py fetches names ftp.gnu.org,
        so build-base-cache run #5 lost m4, mpc, sed and readline to a
        redirector answering 502/504 -- and neither the conglomeration
        tier nor the Void tier carries LFS core packages at all.
        """
        hosts = {
            urlparse(line.strip()).hostname
            for line in self.SOURCES.read_text().splitlines()
            if line.strip().startswith('http')
        }
        assert 'ftpmirror.gnu.org' not in hosts, \
            ("ftpmirror.gnu.org is the redirector the official "
             "downloads/<version> wget-list names; the view/stable list "
             "builder.py fetches uses ftp.gnu.org, and SourceDownloader "
             "re-points either at the GNU mirror tier on failure")


class TestProfilePromiseGuardrails:
    """Profile completeness audit guardrails.

    Every profile promise must map to software a stage really
    installs, and every required archive must be listed exactly once
    in custom-sources.list (duplicate filenames collide on the
    download key, exactly like the systemd-221 incident).
    """

    SOURCES = Path('packages/custom-sources.list')

    JAVA_ARCHIVES = (
        'OpenJDK21U-jdk_x64_linux_hotspot_21.0.9_10.tar.gz',
        'apache-maven-3.9.16-bin.tar.gz',
        'gradle-8.14-bin.zip',
        'apache-tomcat-10.1.56.tar.gz',
        'jenkins.war',
        'docker-28.3.3.tgz',
        'kubectl',
    )

    def _listed_filenames(self):
        return [
            line.strip().rsplit('/', 1)[-1]
            for line in self.SOURCES.read_text().splitlines()
            if line.strip().startswith('http')
        ]

    def test_java_toolchain_sources_are_listed_exactly_once(self):
        """The java-dev stage is fail-fast, so its seven archives must
        be present in custom-sources.list exactly once each."""
        listed = self._listed_filenames()
        for archive in self.JAVA_ARCHIVES:
            count = listed.count(archive)
            assert count == 1, \
                f"{archive} listed {count} times (must be exactly 1)"

    def test_business_isbn_overridden_via_backpan(self):
        """CPAN keeps only the latest release of a distribution, so
        the official wget-list's Business-ISBN-3.012 URL is a
        permanent 404 (nightly #185).  Only custom-sources.list
        overrides the fetched official lists at runtime -- the fix
        in packages/stable/12.4/sources.list had no effect because
        that file is never read at runtime.
        """
        listed = self._listed_filenames()
        assert listed.count('Business-ISBN-3.012.tar.gz') == 1
        content = self.SOURCES.read_text()
        assert ('https://backpan.perl.org/authors/id/B/BR/BRIANDFOY/'
                'Business-ISBN-3.012.tar.gz') in content

    def test_ntp_source_is_not_the_dead_ntp_org_url(self):
        """ntp.org's download URL serves an HTML error page, so nightly
        #187 died with 'gzip: stdin: not in gzip format' in the
        basic-networking stage.  The override must stay on the BLFS
        conglomeration mirror until upstream revives."""
        listed = self._listed_filenames()
        assert listed.count('ntp-4.2.8p18.tar.gz') == 1
        content = self.SOURCES.read_text()
        assert 'www.ntp.org/downloads' not in content
        assert ('https://ftp2.osuosl.org/pub/blfs/conglomeration/ntp/'
                'ntp-4.2.8p18.tar.gz') in content

    def test_cairo_is_stable_release_not_snapshot(self):
        """The cairo 1.17.8 snapshot no longer compiles with the LFS
        12.4 GCC 14 toolchain (ninja stops in util/cairo-script,
        nightly #187); custom-sources.list must pin the current stable
        release used by the BLFS book."""
        listed = self._listed_filenames()
        assert listed.count('cairo-1.18.4.tar.xz') == 1
        content = self.SOURCES.read_text()
        assert 'snapshots/cairo-1.17.8' not in content

    def test_no_dead_jack2_source_is_listed(self):
        """Upstream stopped attaching release assets after v1.9.14, so
        every known jack2-1.9.22 tarball URL is a permanent 404
        (nightly #182).  jack2 stays optional in 24-multimedia.sh
        (pipewire-jack covers the JACK API); the dead entry must not
        come back until a real package-prefixed tarball exists."""
        listed = self._listed_filenames()
        assert listed.count('jack2-1.9.22.tar.gz') == 0

    # Nightly #212: every pin below was either a permanent 404 or a
    # non-book version.  Custom entries are applied last and share the
    # dedup key of the book tarball, so a dead pin silently evicted a
    # live source (08c ended up with no wayland tarball at all) and a
    # non-book major let find_archive's "newest wins" rule build the
    # wrong tree.  The official wget-list is authoritative for all of
    # them; each removal is documented where the pin used to sit.
    RETIRED_PINS = (
        'ImageMagick-7.1.2-27.tar.gz',
        'accountsservice-23.13.92.tar.xz',
        'accountsservice-26.27.3.tar.gz',
        'babl-0.1.110.tar.xz',
        'babl-0.1.98.tar.xz',
        'enscript-1.6.6.tar.gz',
        'gegl-0.4.50.tar.xz',
        'gegl-0.4.8.tar.bz2',
        'gtk+-3.24.43.tar.xz',
        'gtk-4.18.4.tar.xz',
        'hunspell-5.2.3.tar.gz',
        'json-glib-1.10.4.tar.xz',
        'kmod-34.tar.xz',
        'libdrm-2.4.174.tar.xz',
        'libjpeg-turbo-3.1.1.tar.gz',
        'libseccomp-2.6.0.tar.xz',
        'libwacom-0.29.tar.bz2',
        'poppler-25.6.0.tar.xz',
        'poppler-26.08.0.tar.xz',
        'wayland-1.23.1.tar.xz',
        'wayland-1.26.0.tar.gz',
        'wayland-protocols-1.44.tar.xz',
        'xcb-proto-1.18.0.tar.xz',
        'xeyes-1.2.0.tar.xz',
        'xf86-video-fbdev-0.5.0.tar.xz',
        'xkbcommon-1.11.0.tar.gz',
        'xkbcommon-1.13.2.tar.gz',
        'xorgproto-2024.1.1.tar.xz',
    )

    def test_retired_nightly_212_pins_stay_out_of_the_list(self):
        """The pins retired by the nightly #212 source audit must not
        come back: each one costs a live book URL."""
        listed = self._listed_filenames()
        resurrected = [pin for pin in self.RETIRED_PINS if pin in listed]
        assert not resurrected, \
            f"retired pins are back (they evict the live book URL " \
            f"sharing their dedup key): {resurrected}"

    def test_dbus_glib_override_does_not_downgrade_to_0_112(self):
        """dbus-glib 0.112 no longer compiles against the current glib
        headers (the G_TYPE_VALUE_ARRAY deprecation is a hard
        '#pragma GCC error', nightly #189).  The official BLFS
        wget-list already carries the fixed 0.114 release, so
        custom-sources.list must not override it back to 0.112."""
        content = self.SOURCES.read_text()
        assert 'dbus-glib-0.112' not in content

    def test_networking_stage_builds_sqlite_before_nfs_utils(self):
        """nfs-utils configure links every probe program with
        LIBS="-lsqlite3 -levent_core" (the book requires both for the
        fsidd daemon), so sqlite must exist in the chroot first;
        nightly #189 died with 'C compiler cannot create executables'
        because the server stage owning sqlite runs later."""
        content = Path('blfs/23-basic-networking.sh').read_text()
        assert 'run_build required sqlite' in content
        assert content.index('run_build required sqlite') < \
            content.index('run_build required nfs-utils')
        assert 'LIBS="-lsqlite3 -levent_core"' in content

    def test_networking_stage_builds_rpc_chain_before_nfs_utils(self):
        """libtirpc, rpcsvc-proto and rpcbind must precede nfs-utils.

        Nightly #192 (all 12 profiles) died at nfs-utils configure
        with "Please install rpcgen or use --with-rpcgen": glibc no
        longer ships rpc/rpc.h nor rpcgen, and the BLFS book lists
        libtirpc (RPC headers/library) and rpcsvc-proto (rpcgen) as
        REQUIRED nfs-utils dependencies, plus rpcbind at runtime.
        Both tarballs were already downloaded into /sources by the
        official wget-list but no stage ever built them.
        """
        content = Path('blfs/23-basic-networking.sh').read_text()
        nfs_pos = content.index('run_build required nfs-utils')
        for pkg in ('libtirpc', 'rpcsvc-proto', 'rpcbind'):
            pos = content.find(f'run_build required {pkg}')
            assert pos != -1, f"{pkg} build missing from stage 23"
            assert pos < nfs_pos, \
                f"{pkg} must be built before nfs-utils (nightly #192)"
        assert 'build_commands_libtirpc' in content
        assert 'build_commands_rpcsvc_proto' in content
        assert 'build_commands_rpcbind' in content
        assert 'libtirpc) have_pc libtirpc ;;' in content
        assert 'rpcsvc-proto) have_cmd rpcgen ;;' in content
        assert 'rpcbind) have_cmd rpcbind ;;' in content

    def test_libxkbcommon_disables_protocols_missing_at_stage_time(self):
        """libxkbcommon meson must not hard-require libxcb/wayland.

        Nightly #198 (all desktop jobs) died at meson with "X11
        support requires xcb-xkb >= 1.10"; nightly #199 died again
        with "The Wayland xkbcli programs require wayland-client and
        wayland-protocols which were not found".  The BLFS book lists
        libxcb and Wayland/wayland-protocols as recommended only, but
        meson defaults enable-x11/enable-wayland to true and the xorg
        (08b) and wayland (08c) stages run after blfs-libs (08a).
        Both the 08a build and the 08b rebuild must disable each
        feature only when its pkg-config file is absent.
        """
        for script in ('blfs/08a-build-blfs-libs.sh',
                       'blfs/08b-build-xorg.sh'):
            content = Path(script).read_text()
            fn = content.index('build_commands_libxkbcommon()')
            body = content[fn:fn + 1200]
            assert 'have_pc xcb-xkb || x11="-D enable-x11=false"' in body, \
                f"{script} must disable x11 when xcb-xkb is missing"
            assert 'have_pc wayland-client || ' \
                'wayland="-D enable-wayland=false"' in body, \
                f"{script} must disable wayland when wayland-client " \
                "is missing (nightly #199)"

    def test_server_stage_builds_sasl_chain_before_openldap(self):
        """lmdb and cyrus-sasl must precede openldap in stage 25.

        Nightly #199 (all headless jobs) died at openldap configure
        with "Could not locate Cyrus SASL": the book server build
        passes --with-cyrus-sasl, but no stage ever built Cyrus SASL.
        The Cyrus SASL book build in turn passes --with-dblib=lmdb,
        so lmdb must be built first.  Both tarballs
        (LMDB_0.9.33.tar.bz2, cyrus-sasl-2.1.28.tar.gz) are already
        downloaded into /sources by the official wget-list.
        """
        content = Path('blfs/25-server.sh').read_text()
        ldap_pos = content.index('run_build required openldap')
        for pkg in ('lmdb', 'cyrus-sasl'):
            pos = content.find(f'run_build required {pkg}')
            assert pos != -1, f"{pkg} build missing from stage 25"
            assert pos < ldap_pos, \
                f"{pkg} must be built before openldap (nightly #199)"
        assert 'build_commands_lmdb' in content
        assert 'build_commands_cyrus_sasl' in content
        assert '--with-cyrus-sasl' in content
        assert '--with-dblib=lmdb' in content
        assert 'lmdb) [ -f /usr/lib/liblmdb.so ] ;;' in content
        assert 'cyrus-sasl) [ -f /usr/lib/libsasl2.so ] ;;' in content

    def test_libs_stage_builds_vulkan_shader_chain_before_mesa(self):
        """spirv-headers, spirv-tools and glslang must precede mesa.

        Nightly #207 (all desktop jobs) died at mesa meson with
        "Program 'glslangValidator' not found or not executable":
        building any Vulkan driver makes meson hard-require
        glslangValidator, and the book lists Glslang as recommended
        (required for Vulkan support).  Glslang in turn requires
        SPIRV-Tools (book REQUIRED), which requires SPIRV-Headers.
        All three tarballs were already downloaded into /sources by
        the official wget-list.

        Nightly #213 moved mesa to the xorg stage (08b) because the
        book lists the Xorg Libraries as a REQUIRED mesa dependency.
        The shader chain stays in blfs-libs (08a), which runs before
        08b, so it still precedes mesa; mesa is software-only now and
        no longer needs glslangValidator, but the proven-good chain is
        left in place.
        """
        content = Path('blfs/08a-build-blfs-libs.sh').read_text()
        assert 'run_build required mesa' not in content, \
            "mesa moved to the xorg stage 08b (nightly #213)"
        assert 'run_build required mesa' in \
            Path('blfs/08b-build-xorg.sh').read_text(), \
            "mesa must be built by the later xorg stage (08b)"
        for pkg in ('spirv-headers', 'spirv-tools', 'glslang'):
            pos = content.find(f'run_build required {pkg}')
            assert pos != -1, f"{pkg} build missing from stage 08a"
        assert 'build_commands_spirv_headers' in content
        assert 'build_commands_spirv_tools' in content
        assert 'build_commands_glslang' in content
        assert 'spirv-headers)       [ -d /usr/include/spirv ] ;;' \
            in content
        assert 'spirv-tools)         [ -f /usr/lib/libSPIRV-Tools.so ] ;;' \
            in content
        assert 'glslang)             have_cmd glslang ;;' in content
        assert 'ALLOW_EXTERNAL_SPIRV_TOOLS=ON' in content
        assert 'SPIRV-Headers_SOURCE_DIR=/usr' in content

    def test_xorg_stage_mesa_defaults_software_only_but_allows_hardware(self):
        """mesa defaults to software-only softpipe but honours a hardware knob.

        Nightly #208/#210 proved the offline chroot cannot build the
        LLVM/libclc/rustc stack that -D vulkan-drivers=auto or a hardware
        gallium driver needs, so the DEFAULT must stay softpipe + no Vulkan +
        -D llvm=disabled to keep CI green.  lfs-x11-contract.md 3.3 still wants
        GLX + DRI3 on a hardware DDX for a real lg3d host, so the gallium driver
        and the llvm toggle are now read from the graphics.mesa_* config keys
        (LFS_CONFIG_GRAPHICS_MESA_*).  DRI3 is no longer a meson option: Mesa
        dropped it upstream (Sept 2024) and builds DRI3 unconditionally for the
        X11/GLX platform, so passing -D dri3=enabled aborts Mesa 25.1.8 with
        `ERROR: Unknown options: "dri3"` (Nightly Project Looking Glass Builds
        #36).  The flag must therefore be absent; contract 3.3 is satisfied by
        Mesa's built-in DRI3.
        """
        content = Path('blfs/08b-build-xorg.sh').read_text()
        # Comment lines may quote the book's default; only the actual
        # meson invocation matters.
        code = "\n".join(
            ln for ln in content.splitlines()
            if not ln.lstrip().startswith('#')
        )
        assert '-D vulkan-drivers=auto' not in code, \
            "mesa must not use vulkan-drivers=auto offline (nightly #208)"
        assert '-D gallium-drivers=auto' not in code, \
            "mesa must not use gallium-drivers=auto offline (nightly #210)"
        assert '-D video-codecs=all' not in code, \
            "mesa must drop video-codecs (softpipe has no video backend)"
        assert '-D vulkan-drivers=""' in code, \
            "mesa must build no Vulkan drivers offline (nightly #210)"
        # Driver + LLVM are config-driven.  DRI3 is built-in to Mesa 25.1+
        # (the `dri3` meson option was removed upstream), so the flag must NOT
        # be passed or meson aborts with `Unknown options: "dri3"` (#36).
        assert '-D gallium-drivers="$gallium"' in code, \
            "gallium driver must come from the graphics.mesa_gallium_drivers knob"
        assert '-D llvm="$llvm"' in code, \
            "llvm toggle must come from the graphics.mesa_llvm knob"
        assert '-D dri3=' not in code, \
            "Mesa 25.1+ removed the dri3 option; passing it aborts meson (#36)"
        assert 'MESA_GALLIUM_DRIVERS="${LFS_CONFIG_GRAPHICS_MESA_GALLIUM_DRIVERS:-softpipe}"' \
            in content, "the default gallium driver must stay softpipe offline"
        assert 'MESA_LLVM="${LFS_CONFIG_GRAPHICS_MESA_LLVM:-disabled}"' \
            in content, "the default llvm toggle must stay disabled (#210)"

    def test_xorg_stage_builds_for_xorg_only_desktop_none_profile(self):
        """The xorg stage must build Xorg for an xorg_only, desktop:none profile.

        The lg3d profile is desktop:none + xorg_only:true; builder.py schedules
        the xorg stage for it (get_build_stages' `elif _xorg_only` branch) and
        lfs-x11-contract.md requires a bare Xorg :0 with the video driver stack.
        The stage used to bail on `[ "$DESKTOP_TYPE" = "none" ]`, so lg3d shipped
        with no X server and no xinit -- the lg3d-compositor.service unit's
        `xinit ... Xorg :0` could never start (nightly lg3d-20261023 logged the
        "No desktop requested; skipping Xorg" line then a missing /usr/bin/xinit
        warning).  The skip must be gated on the exported LFS_PROFILE_XORG_ONLY
        flag so an X11-only profile still builds Xorg while a genuine headless
        profile keeps skipping it.
        """
        content = Path('blfs/08b-build-xorg.sh').read_text()
        assert 'XORG_ONLY="${LFS_PROFILE_XORG_ONLY:-false}"' in content, \
            "the xorg stage must read the profile's xorg_only flag"
        assert '[ "$DESKTOP_TYPE" = "none" ] && [ "$XORG_ONLY" != "true" ]' \
            in content, \
            "the desktop=none skip must be gated on xorg_only so lg3d builds " \
            "a bare Xorg (lfs-x11-contract.md)"
        # The old unconditional bail must be gone.
        assert '[ "$DESKTOP_TYPE" = "none" ] && {' not in content, \
            "the unconditional desktop=none Xorg skip must be replaced"

    def test_blfs_libs_stage_builds_for_xorg_only_desktop_none_profile(self):
        """08a must build the BLFS core libs for an xorg_only, desktop:none profile.

        builder.py schedules BOTH blfs-libs (08a) and xorg (08b) for the lg3d
        profile via get_build_stages' `elif _xorg_only` branch, and 08b
        fail-fasts when glib-2.0/cairo/pango/freetype2/fontconfig/gdk-pixbuf-2.0
        are absent (its prerequisite probe).  08a used to bail on
        `[ "$DESKTOP_TYPE" = "none" ]`, so the libs were never built and the
        xorg stage died with "Missing BLFS library prerequisites" (nightly
        lg3d run 39944433235, after the 08b skip was fixed).  The 08a skip must
        be gated on the exported LFS_PROFILE_XORG_ONLY flag exactly like 08b, so
        the whole X11-only chain builds.
        """
        content = Path('blfs/08a-build-blfs-libs.sh').read_text()
        assert 'XORG_ONLY="${LFS_PROFILE_XORG_ONLY:-false}"' in content, \
            "the blfs-libs stage must read the profile's xorg_only flag"
        assert '[ "$DESKTOP_TYPE" = "none" ] && [ "$XORG_ONLY" != "true" ]' \
            in content, \
            "the desktop=none skip must be gated on xorg_only so lg3d builds " \
            "the BLFS core libs the xorg stage requires"
        assert '[ "$DESKTOP_TYPE" = "none" ] && {' not in content, \
            "the unconditional desktop=none blfs-libs skip must be replaced"

    def test_lg3d_stage_wires_iso_contract_mode(self):
        """The lg3d stage must default to the --iso composited-desktop mode.

        lfs-iso-contract.md 3 mandates launching `run-lg3d.sh --iso -x` (BOTH
        flags): --iso alone adds only -PcompositedDesktop and silently loads the
        non-compositor lgconfig_1p_nox.xml, so no X11CompositorSession is
        published and the process-isolated MDI hosting never starts (5.1).  The
        stage maps the `iso` profile mode onto `--iso -x`, falls back to iso when
        LFS_PROFILE_LG3D_MODE is unset, and keeps the contract's canonical
        lg3d-compositor.service unit name for that session.
        """
        content = Path('blfs/30-install-lg3d.sh').read_text()
        assert 'LG3D_MODE="${LFS_PROFILE_LG3D_MODE:-iso}"' in content, \
            "the lg3d stage must default to the --iso contract mode"
        assert 'LG3D_FLAG="--iso -x"' in content, \
            "iso mode must pass both --iso and -x (lfs-iso-contract.md 5.1)"
        assert 'run-lg3d.sh --iso -x' in content, \
            "the xsessions entry / selector must launch run-lg3d.sh --iso -x"
        # iso keeps the contract's canonical lg3d-compositor.service unit name.
        assert 'UNIT_NAME="lg3d-${UNIT_BASE}.service"' in content
        assert 'UNIT_BASE="compositor"' in content

    def test_lg3d_xinitrc_write_is_guarded_against_missing_home(self):
        """The convenience .xinitrc write must not abort the lg3d stage.

        The inner chroot script wrote `cat > /home/lfs/.xinitrc` unguarded; the
        base-cache resume tree never creates /home/lfs, so the redirect died
        with "No such file or directory" and, under `set -euo pipefail`, took
        the whole lg3d stage down with exit 1 (nightly lg3d-20260930 line 89 and
        lg3d-20261023 line 93 -- the lg3d ISO was never produced, only the
        minimal canary).  The .xinitrc is just a `startx` convenience; the boot
        session is the systemd lg3d-compositor.service unit / sysvinit inittab
        respawn, so the write must be guarded by a directory check and degrade
        to a warning instead of failing the stage.
        """
        content = Path('blfs/30-install-lg3d.sh').read_text()
        assert 'if [ -d /home/lfs ]; then' in content, \
            "the .xinitrc write must be guarded by a /home/lfs existence check"
        # Match the real heredoc write, not the comment that quotes it.
        assert "cat > /home/lfs/.xinitrc <<'EOF'" in content
        guard_pos = content.index('if [ -d /home/lfs ]; then')
        write_pos = content.index("cat > /home/lfs/.xinitrc <<'EOF'")
        assert guard_pos < write_pos, \
            "the .xinitrc write must sit inside the /home/lfs guard"
        assert 'skipping the convenience .xinitrc' in content, \
            "a missing /home/lfs must warn, not abort the stage"

    def test_lg3d_stage_offers_all_five_modes_at_login(self):
        """The lg3d greeter must list all five modes, dev included.

        LightDM's greeter offers every /usr/share/xsessions/lg3d-*.desktop
        entry, so the user picks a mode at the login screen.  The stage used to
        write only four (iso/compositor/2d/swing); the `dev` mode -- run-lg3d.sh
        with no flag, the 3D desktop in an ordinary window -- was missing from
        both the xsessions directory and the lg3d-session-select menu.  All five
        .desktop entries must be written and the selector must offer dev both
        interactively (choice 5) and in its non-interactive fallbacks.
        """
        content = Path('blfs/30-install-lg3d.sh').read_text()
        # All five xsessions entries, dev included.
        for mode in ('iso', 'compositor', '2d', 'swing', 'dev'):
            assert f'/usr/share/xsessions/lg3d-{mode}.desktop' in content, \
                f"lg3d-{mode}.desktop xsessions entry must be written"
        # The dev entry launches run-lg3d.sh with no flag.
        assert 'Name=Project Looking Glass (Dev)' in content
        dev_entry = content.index('lg3d-dev.desktop')
        assert 'Exec=/opt/lg3d/run-lg3d.sh\n' in content[dev_entry:dev_entry + 220], \
            "the dev xsessions entry must exec run-lg3d.sh with no mode flag"
        # Interactive selector offers choice 5 (dev) and a [1-5] prompt.
        assert '5) Dev Desktop (3D desktop in an ordinary window)' in content
        assert 'Choice [1-5]' in content
        assert '5) exec /opt/lg3d/run-lg3d.sh ;;' in content
        # Both fallback case arms map dev -> run-lg3d.sh (no flag).
        assert content.count('dev) exec /opt/lg3d/run-lg3d.sh ;;') == 2, \
            "the dev mode must appear in both selector fallback case arms"

    def test_display_manager_stage_builds_greeter_for_xorg_only_lg3d(self):
        """08d must build LightDM for an xorg_only, desktop:none lg3d profile.

        The lg3d profile is desktop:none + xorg_only:true but now enables a
        display manager.  08d used to bail unconditionally on
        `[ "$DESKTOP_TYPE" = "none" ]`, so lg3d got no greeter.  The skip must
        now be gated: it stays for a genuine headless desktop=none profile, but
        an xorg_only profile that requested a DM proceeds and configures a
        bare-X lg3d greeter.  The inner chroot script runs under `env -i`, so
        the LG3D_GREETER decision has to be passed into it explicitly.
        """
        content = Path('blfs/08d-build-display-manager.sh').read_text()
        assert 'XORG_ONLY="${LFS_PROFILE_XORG_ONLY:-false}"' in content, \
            "08d must read the profile's xorg_only flag"
        assert 'DISPLAY_MANAGER="${LFS_PROFILE_DISPLAY_MANAGER:-false}"' in content, \
            "08d must read the profile's display_manager flag"
        assert 'LG3D_GREETER=false' in content
        assert 'LG3D_GREETER=true' in content
        # The unconditional bail must be gone, replaced by a DM-aware skip.
        assert '[ "$DESKTOP_TYPE" = "none" ] && {' not in content, \
            "the unconditional desktop=none DM skip must be replaced"
        assert 'if [ "$DESKTOP_TYPE" = "none" ] && [ "$LG3D_GREETER" != "true" ]; then' \
            in content, \
            "the desktop=none skip must be gated on the lg3d greeter case"
        # The greeter flag crosses the `env -i` chroot boundary explicitly.
        assert 'LG3D_GREETER="$LG3D_GREETER" \\' in content, \
            "LG3D_GREETER must be passed into the inner chroot script"

    def test_display_manager_lg3d_greeter_conf_has_no_autologin(self):
        """The lg3d greeter lightdm.conf must not autologin or wrap startxfce4.

        lg3d has no conventional desktop, so the hardcoded xfce config
        (session-wrapper=/usr/bin/startxfce4 + autologin-*) would break it:
        there is no startxfce4 and autologin would skip the mode picker.  The
        lg3d branch must write a bare greeter that defaults to the lg3d-iso
        session with NO session-wrapper and NO autologin-* keys, while the
        xfce/autologin path stays byte-identical for real desktops.
        """
        content = Path('blfs/08d-build-display-manager.sh').read_text()
        assert 'if [ "${LG3D_GREETER:-false}" = "true" ]; then' in content
        # Isolate the lg3d branch's lightdm.conf heredoc body (not the comment
        # above it, which legitimately mentions the keys it omits).
        guard = content.index('if [ "${LG3D_GREETER:-false}" = "true" ]; then')
        else_pos = content.index('\nelse\n', guard)
        branch = content[guard:else_pos]
        conf_start = branch.index("<<'LDMCONF'") + len("<<'LDMCONF'")
        conf_end = branch.index('LDMCONF', conf_start)
        lg3d_conf = branch[conf_start:conf_end]
        assert 'user-session=lg3d-iso' in lg3d_conf, \
            "the lg3d greeter must default to the lg3d-iso session"
        assert 'greeter-session=lightdm-gtk-greeter' in lg3d_conf
        assert 'session-wrapper' not in lg3d_conf, \
            "the lg3d greeter must not set a session-wrapper (no startxfce4)"
        assert 'autologin' not in lg3d_conf, \
            "the lg3d greeter must not autologin; the user picks a mode"
        # The real-desktop path keeps the xfce autologin config verbatim.
        assert 'user-session=xfce' in content
        assert 'session-wrapper=/usr/bin/startxfce4' in content
        assert 'autologin-session=xfce' in content

    def test_lg3d_stage_creates_live_user_only_for_a_live_build(self):
        """blfs/30 must create a passwordless live user, gated on live_system.

        The lg3d live ISO boots to the blfs/08d greeter with autologin off, so
        it needs a credential-less account to be usable off the media.  The
        account must be created only when LFS_PROFILE_LIVE_SYSTEM is true (an
        installed, non-live lg3d build must not carry it), must join wheel
        (blfs/22's passwordless-Calamares polkit rule) and autologin, and must
        be passwordless.  It is created while the chroot mounts are still up.
        """
        content = Path('blfs/30-install-lg3d.sh').read_text()
        assert 'LIVE_SYSTEM=false' in content
        assert 'if [ "${LFS_PROFILE_LIVE_SYSTEM:-false}" = "true" ]; then' \
            in content, "blfs/30 must read the profile's live_system flag"
        assert 'LIVE_SYSTEM=true' in content
        assert 'create_live_user() {' in content
        # The creation is gated so a non-live build never adds the account.
        gate = content.index('create_live_user() {')
        body = content[gate:content.index('\n}', gate)]
        assert 'if [ "$LIVE_SYSTEM" != "true" ]; then' in body
        assert 'return 0' in body
        assert 'groupadd -f wheel' in body
        assert 'groupadd -f autologin' in body
        assert 'useradd -m -G wheel,autologin -s /bin/bash live' in body
        assert 'passwd -d live' in body, "the live user must be passwordless"
        # The function is actually invoked in native mode (def + one call).
        # Counted on the two code forms rather than on the bare name: the name
        # also appears in the prose comment explaining the group membership, and
        # a plain substring count failed there while the wiring this guard
        # protects was exactly what it should be.
        assert content.count('create_live_user() {') == 1, \
            "create_live_user must be defined exactly once"
        calls = [ln.strip() for ln in content.splitlines()]
        assert calls.count('create_live_user') == 1, \
            "create_live_user must be called exactly once, on its own line"

    def test_calamares_stage_injects_lg3d_install_wblfs_menu_entry(self):
        """blfs/22 must inject an idempotent 'Install WBLFS' LG3D menu item.

        lg3d boots into Project Looking Glass, whose start menu is data-driven
        from startmenu.lgcfg (extracted to /opt/lg3d by blfs/30, which runs
        first).  The installer launcher lives in that menu, not in an XDG
        autostart.  The injection must target the System group, launch
        `pkexec calamares` (matching blfs/22's passwordless wheel polkit rule),
        insert before the closing </java>, and be idempotent so an archive that
        already ships the entry is not duplicated.
        """
        content = Path('blfs/22-calamares-installer.sh').read_text()
        assert 'LG_STARTMENU="$LFS/opt/lg3d/lg3d-core/src/etc/lg3d/' \
            'startmenu.lgcfg"' in content
        # Idempotent guard: skip when the entry is already present.
        assert "! grep -q 'Install WBLFS (LG3D)' \"$LG_STARTMENU\"" in content
        # The item launches calamares via pkexec and lands in the System group.
        assert '<string>pkexec calamares</string>' in content
        assert '<string>Install WBLFS (LG3D)</string>' in content
        menu_start = content.index('cat >"$LG_ITEM"')
        menu_item = content[menu_start:content.index('LGITEM', menu_start + 20)]
        assert '<void property="menuGroup">' in menu_item
        assert '<string>System</string>' in menu_item
        # Inserted immediately before the closing </java> tag.
        assert '/<\\/java>/ && !inserted {' in content
        # The write goes back through run_privileged (root-owned $LFS file).
        assert 'run_privileged tee "$LG_STARTMENU" >/dev/null <"$LG_OUT"' \
            in content

    def test_calamares_stage_removes_live_user_on_install(self):
        """blfs/22 must strip the live account from the installed system.

        The live ISO's passwordless wheel+autologin `live` account is unpacked
        onto the target with the squashfs, so it must not survive the install.
        The lfs-cleanup helper only removed /home/live and was never wired into
        the settings.conf sequence, so the account persisted.  A shellprocess
        step – added to the exec sequence before umount – must `userdel -r live`
        and drop the live-session launchers in the target root.
        """
        content = Path('blfs/22-calamares-installer.sh').read_text()
        # shellprocess is wired into the installer exec sequence.
        assert '- shellprocess  # Remove live-ISO-only artifacts from the target' \
            in content
        seq_pos = content.index('- shellprocess')
        assert content.index('- umount') > seq_pos, \
            "shellprocess must run before umount while the target is mounted"
        # Its config removes the live account (non-fatal) and the launchers.
        assert 'write_file /etc/calamares/modules/shellprocess.conf 0644' \
            in content
        sp_start = content.index("<<'SHELLPROC'")
        sp_conf = content[sp_start:content.index('SHELLPROC', sp_start + 15)]
        assert '- -userdel -r live' in sp_conf, \
            "the live account must be removed (leading '-' = non-fatal)"
        assert 'dontChroot: false' in sp_conf
        # The lfs-cleanup helper matches: it drops the account, not just home.
        assert 'chroot "$ROOT" /usr/sbin/userdel -r live' in content

    def test_server_stage_builds_liburcu_libuv_before_bind(self):
        """liburcu and libuv must precede bind in stage 25.

        Nightly #207 (all headless jobs) died at bind configure with
        "Package requirements (liburcu >= 0.10.0 liburcu-cds >=
        0.10.0) were not met"; the book lists liburcu and libuv as
        REQUIRED bind dependencies, but no stage built them.  The
        liburcu tarball ships as userspace-rcu-<version>, so
        prep_src must resolve that prefix.
        """
        content = Path('blfs/25-server.sh').read_text()
        bind_pos = content.index('run_build required bind')
        for pkg in ('liburcu', 'libuv'):
            pos = content.find(f'run_build required {pkg}')
            assert pos != -1, f"{pkg} build missing from stage 25"
            assert pos < bind_pos, \
                f"{pkg} must be built before bind (nightly #207)"
        assert 'build_commands_liburcu' in content
        assert 'build_commands_libuv' in content
        assert 'liburcu) archive="$(find_archive userspace-rcu)" ;;' \
            in content
        assert 'liburcu) have_pc liburcu ;;' in content
        assert 'libuv) have_pc libuv ;;' in content

    def test_server_stage_samba_venv_failure_is_non_fatal(self):
        """samba must fall back to system python3 when the venv pip fails.

        Nightly #208 (all headless jobs) died at samba with "No matching
        distribution found for cryptography": the book creates a venv and
        pip-installs cryptography/pyasn1/iso8601 for the AD DC features,
        but the chroot is offline so pip cannot reach PyPI.  Since the
        build already passes --without-ad-dc, a failed venv must degrade
        to the system python3 instead of `return 1`-ing the whole stage.
        """
        content = Path('blfs/25-server.sh').read_text()
        assert 'build_commands_samba' in content
        assert 'install cryptography pyasn1 iso8601 || return 1' not in content, \
            "samba venv pip failure must be non-fatal (nightly #208)"
        assert 'building with system python3' in content
        assert '--without-ad-dc' in content

    def test_server_stage_builds_gnutls_chain_before_samba(self):
        """nettle, gnutls, Parse-Yapp and krb5 must precede samba (stage 25).

        Nightly #210 (all headless jobs) died at samba configure with
        "Checking for GnuTLS >= 3.6.13 : not found": the headless
        profiles skip blfs-libs (08a), so nothing provides GnuTLS, and
        GnuTLS in turn requires nettle.  Once GnuTLS is satisfied two
        further Required samba deps surface: Parse-Yapp (samba's pidl
        IDL compiler, needed at make time and not probed by configure)
        and MIT krb5 (the book's --with-system-mitkrb5 is mandatory
        alongside --without-ad-dc).  nettle/gnutls stay required; the
        samba-only pieces and samba itself are optional so a residual
        offline issue can never again block an otherwise-good build.
        """
        content = Path('blfs/25-server.sh').read_text()
        assert 'run_build optional samba' in content, \
            "samba must be optional so a residual dep cannot block (#210)"
        samba_pos = content.index('run_build optional samba')
        for pkg in ('nettle', 'gnutls'):
            pos = content.find(f'run_build required {pkg}')
            assert pos != -1, f"{pkg} build missing from stage 25"
            assert pos < samba_pos, \
                f"{pkg} must be built before samba (nightly #210)"
        for pkg in ('parse-yapp', 'krb5'):
            pos = content.find(f'run_build optional {pkg}')
            assert pos != -1, f"{pkg} build missing from stage 25"
            assert pos < samba_pos, \
                f"{pkg} must be built before samba (nightly #210)"
        assert 'build_commands_nettle' in content
        assert 'build_commands_gnutls' in content
        assert 'build_commands_parse_yapp' in content
        assert 'build_commands_krb5' in content
        assert '--with-included-unistring' in content
        assert '--without-p11-kit' in content
        assert '--with-system-mitkrb5' in content
        assert 'nettle) have_pc nettle ;;' in content
        assert 'gnutls) have_pc gnutls ;;' in content
        assert 'krb5) have_cmd krb5-config ;;' in content
        assert 'perl -MParse::Yapp::Driver -e1' in content

    def test_libs_stage_builds_mesa_python_modules_before_mesa(self):
        """mako, cython and pyyaml must precede mesa in stage 08a.

        Nightly #212 (every desktop job) died at mesa meson with
        "../meson.build:958:2: ERROR: Problem encountered: Python (3.x)
        mako module >= 0.8.0 required to build mesa."; the book lists
        Mako AND PyYAML as REQUIRED mesa dependencies (meson.build:967
        aborts on the yaml module right after mako), and PyYAML in turn
        requires Cython plus libyaml, which phase 9 of this stage builds.
        The chroot is offline, so the three modules are installed with
        the book's pip3 wheel / pip3 install --no-index idiom and never
        contact PyPI.

        Nightly #213 moved mesa to the xorg stage (08b); the modules
        stay in blfs-libs (08a), which runs first, so they still
        precede mesa and 08b picks them up through pkg-config/python.
        """
        content = Path('blfs/08a-build-blfs-libs.sh').read_text()
        assert 'run_build required mesa' not in content, \
            "mesa moved to the xorg stage 08b (nightly #213)"
        for pkg in ('mako', 'cython', 'pyyaml'):
            pos = content.find(f'run_build required {pkg}')
            assert pos != -1, f"{pkg} build missing from stage 08a"
        assert content.index('run_build required libyaml') < \
            content.index('run_build required pyyaml'), \
            "libyaml must precede pyyaml (its C extension links to it)"
        for fn in ('build_commands_mako', 'build_commands_cython',
                   'build_commands_pyyaml'):
            assert fn in content, f"{fn} missing from stage 08a"
        assert '--no-build-isolation' in content
        assert '--no-index --find-links dist' in content, \
            "the offline pip3 idiom must never reach PyPI"
        assert "mako)                python3 -c 'import mako' " \
            ">/dev/null 2>&1 ;;" in content
        assert "cython)              python3 -c 'import Cython' " \
            ">/dev/null 2>&1 ;;" in content
        assert "pyyaml)              python3 -c 'import yaml' " \
            ">/dev/null 2>&1 ;;" in content

    def test_server_stage_builds_libtasn1_before_gnutls(self):
        """libtasn1 must precede gnutls in stage 25.

        Nightly #212 (every headless job) died at gnutls configure with
        "checking for libtasn1 >= 4.9... no" followed by "*** Libtasn1
        4.9 was not found. To use the included one, use
        --with-included-libtasn1": GnuTLS does NOT fall back on its
        bundled copy on its own, it aborts.  The book lists libtasn1 as
        a Recommended GnuTLS dependency; 08a builds it for the desktop
        profiles but the headless ones skip that stage.
        """
        content = Path('blfs/25-server.sh').read_text()
        gnutls_pos = content.index('run_build required gnutls')
        pos = content.find('run_build required libtasn1')
        assert pos != -1, "libtasn1 build missing from stage 25"
        assert pos < gnutls_pos, \
            "libtasn1 must be built before gnutls (nightly #212)"
        assert 'build_commands_libtasn1' in content
        assert 'libtasn1) have_pc libtasn1 ;;' in content
        assert '--with-included-libtasn1' in content, \
            "gnutls must fall back on its bundled copy when the " \
            "system libtasn1 is missing"

    def test_java_dev_stage_has_no_silent_skip_guards(self):
        """The old `if ls <tarball>` guards logged success on an image
        without Java; the stage must stay fail-fast."""
        import re
        content = Path('blfs/12-install-java-dev.sh').read_text()
        assert not re.search(r'(?m)^\s*if ls ', content), \
            "java-dev stage must not silently skip missing archives"
        assert 'require_file' in content, \
            "java-dev stage must resolve required archives via require_file"
        assert 'set -euo pipefail' in content

    def test_java_dev_restores_gradle_executable_bit(self):
        """Gradle is unzipped with `python3 -m zipfile -e`, which drops the
        Unix permission bits, so bin/gradle lands non-executable.

        Nightly #251 (lg3d/systemd/x86_64) died at java-dev exit 126 with
        `/usr/lib/gradle/bin/gradle: Permission denied`: the chmod +x must
        run before the `gradle --version` probe that verifies the install.
        """
        content = Path('blfs/12-install-java-dev.sh').read_text()
        chmod = 'chmod +x /usr/lib/gradle/bin/*'
        probe = '/usr/lib/gradle/bin/gradle --version'
        assert chmod in content, \
            "gradle launcher must be made executable after unzip " \
            "(python3 -m zipfile drops the permission bits)"
        assert content.index(chmod) < content.index(probe), \
            "chmod +x must precede the `gradle --version` probe " \
            "(nightly #251, exit 126 Permission denied)"

    def test_networking_stage_builds_dhcpcd_and_networkmanager(self):
        content = Path('blfs/23-basic-networking.sh').read_text()
        assert 'run_build required dhcpcd' in content
        assert 'run_build required libndp' in content
        assert 'build_commands_networkmanager' in content

    def test_multimedia_stage_builds_jack2(self):
        content = Path('blfs/24-multimedia.sh').read_text()
        assert 'run_build optional jack2' in content
        assert 'build_commands_jack2' in content

    def test_applications_stage_builds_emacs_for_gnu_free(self):
        content = Path('blfs/10-build-applications.sh').read_text()
        assert 'gnu-free*) APPS_TO_BUILD="$APPS_TO_BUILD,emacs"' in content
        assert 'build_emacs()' in content


class TestFindArchiveVersionSelection:
    """find_archive must pick the newest version among duplicates.

    Nightly #174 (minimal/sysvinit/x86_64) failed exactly like #173
    even though custom-sources.list was fixed: the nightly restores
    the packages-cache-latest release into sources/, and that cache
    still carried the stale systemd-221 and systemd-256.20 tarballs
    next to systemd-257.8.  find_archive returned the first
    glob-order match (the oldest name), so the chapter 8 udev case
    deterministically ran against systemd-221 again.  Every copy now
    sorts the versioned candidates and returns the newest.
    """

    STAGE_DIRS = ('lfs', 'blfs')

    def _stage_scripts_with_find_archive(self):
        for dirname in self.STAGE_DIRS:
            for script in sorted(Path(dirname).glob('*.sh')):
                content = script.read_text()
                if 'find_archive()' in content:
                    yield script, content

    def test_no_stage_picks_the_first_glob_order_tarball(self):
        offenders = [
            str(script)
            for script, content in self._stage_scripts_with_find_archive()
            if '"${tier1[0]}"' in content
        ]
        assert not offenders, \
            f"glob-order selection resurrects stale cached tarballs " \
            f"in: {offenders}"

    def test_versioned_selection_sorts_by_version(self):
        for script, content in self._stage_scripts_with_find_archive():
            assert 'sort -V' in content, \
                f"{script} find_archive must sort candidates by version"

    def test_find_archive_prefers_newest_systemd(self, tmp_path):
        """Replay nightly #174: three systemd tarballs in sources/.

        The LFS 12.4 udev case expects the systemd-257.8 layout
        (rules.d/), so find_archive must return the newest tarball
        even when older duplicates are present.
        """
        import re

        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        match = re.search(r'(find_archive\(\) \{.*?\n\})', content,
                          re.DOTALL)
        assert match, "find_archive not found in lfs/05b"

        workdir = tmp_path / 'sources'
        workdir.mkdir()
        for name in ('systemd-221.tar.xz', 'systemd-256.20.tar.gz',
                     'systemd-257.8.tar.gz'):
            (workdir / name).write_bytes(b'')

        probe = tmp_path / 'probe.sh'
        probe.write_text(
            f"set -euo pipefail\n{match.group(1)}\n"
            f"cd '{workdir}'\nfind_archive systemd\n")
        result = subprocess.run(['bash', str(probe)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        assert result.stdout.strip() == 'systemd-257.8.tar.gz', \
            f"find_archive picked {result.stdout.strip()!r}"


class TestStandaloneSwitchSameFileGuards:
    """The /bin/bash re-links must survive usr-merged layouts.

    Nightly #176 (minimal/sysvinit/x86_64) compiled the whole system
    and died on the very last line of lfs-system: on a fresh disk
    image host/04 creates bin -> usr/bin symlinks, so after chapter 8
    installs the final bash, /bin/bash and /usr/bin/bash are one file
    and `ln -sfn /usr/bin/bash /bin/bash` aborts with "are the same
    file" under set -e.  Every such re-link is now guarded with -ef.
    """

    def test_lfs_system_payload_guards_the_standalone_links(self):
        import re

        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        assert '[ /bin/bash -ef /usr/bin/bash ] || ' \
            'ln -sfn /usr/bin/bash /bin/bash' in content
        assert '[ /bin/sh -ef /bin/bash ] || ln -sfn bash /bin/sh' \
            in content
        assert not re.search(r'(?m)^ln -sfn /usr/bin/bash /bin/bash$',
                             content)
        assert not re.search(r'(?m)^ln -sfn bash /bin/sh$', content)

    def test_lfs_system_postbuild_relink_is_same_file_guarded(self):
        content = Path('lfs/05b-build-lfs-system.sh').read_text()
        assert '[ "$LFS/bin/bash" -ef "$LFS/usr/bin/bash" ] ||' in content
        assert '[ "$LFS/bin/sh" -ef "$LFS/bin/bash" ] ||' in content

    def test_lfs_basic_bootstrap_links_are_same_file_guarded(self):
        content = Path('lfs/05a-build-lfs-basic.sh').read_text()
        assert '[ "$LFS/bin/bash" -ef "$LFS/tools/bin/bash" ] ||' in content
        assert '[ "$LFS/bin/sh" -ef "$LFS/bin/bash" ] ||' in content

    def test_merged_usr_layout_replay(self, tmp_path):
        """Reproduce nightly #176: bin -> usr/bin, one real bash.

        The unguarded ln -sfn must fail with "same file" (GNU ln) and
        the guarded form must complete under set -e.
        """
        version = subprocess.run(['ln', '--version'],
                                 capture_output=True, text=True)
        if version.returncode != 0 or 'coreutils' not in version.stdout:
            pytest.skip('replay requires GNU coreutils ln')

        (tmp_path / 'usr' / 'bin').mkdir(parents=True)
        (tmp_path / 'usr' / 'bin' / 'bash').write_bytes(b'#!/bin/sh\n')
        os.symlink('usr/bin', str(tmp_path / 'bin'))

        unguarded = (
            f"set -e; ln -sfn {tmp_path}/usr/bin/bash "
            f"{tmp_path}/bin/bash")
        bad = subprocess.run(['bash', '-c', unguarded],
                             capture_output=True, text=True)
        assert bad.returncode != 0, \
            "unguarded ln -sfn should fail on the same file"
        assert 'same file' in bad.stderr

        guarded = (
            f"set -e; [ {tmp_path}/bin/bash -ef {tmp_path}/usr/bin/bash ] "
            f"|| ln -sfn {tmp_path}/usr/bin/bash {tmp_path}/bin/bash; "
            f"echo ok")
        good = subprocess.run(['bash', '-c', guarded],
                              capture_output=True, text=True)
        assert good.returncode == 0, good.stderr
        assert 'ok' in good.stdout


class TestKnowledgeStageGuardrails:
    """Guardrails for the optional 'knowledge' AI assistant stage.

    blfs/28-knowledge.sh wires a free, fully local Ollama-based
    assistant. Because it is opt-in, installs a third-party binary and
    generates a CLI that fronts an LLM, the stage must stay strictly
    gated, checksum-verified, loopback-only, and must never execute
    model output.
    """

    SCRIPT = Path('blfs/28-knowledge.sh')

    @pytest.fixture(scope='class')
    def content(self):
        return self.SCRIPT.read_text()

    def test_script_exists_and_is_strict(self, content):
        assert self.SCRIPT.exists(), "28-knowledge.sh stage must exist"
        assert 'set -euo pipefail' in content

    def test_stage_is_opt_in(self, content):
        """Disabled builds must not touch the assistant at all."""
        assert 'LFS_CONFIG_KNOWLEDGE_ENABLED:-false' in content
        assert 'stage skipped' in content

    def test_disabled_stage_exits_zero(self, tmp_path):
        env = dict(os.environ)
        env['LFS'] = str(tmp_path)
        env.pop('LFS_CONFIG_KNOWLEDGE_ENABLED', None)
        result = subprocess.run(['bash', str(self.SCRIPT)],
                                capture_output=True, text=True, env=env)
        assert result.returncode == 0, result.stderr
        assert 'stage skipped' in result.stdout

    def test_enabled_without_sha256_aborts(self, tmp_path):
        env = dict(os.environ)
        env['LFS'] = str(tmp_path)
        env['LFS_CONFIG_KNOWLEDGE_ENABLED'] = 'true'
        env.pop('LFS_CONFIG_KNOWLEDGE_ENGINE_SHA256', None)
        result = subprocess.run(['bash', str(self.SCRIPT)],
                                capture_output=True, text=True, env=env)
        assert result.returncode != 0
        assert 'engine_sha256 must be pinned' in result.stderr

    def test_engine_requires_pinned_sha256(self, content):
        """The pin is still mandatory even though the build unpacks
        nothing: it is the digest the on-demand installer verifies, so an
        unpinned stage would ship an installer that trusts whatever the
        network returns."""
        assert 'knowledge.engine_sha256 must be pinned' in content
        assert "SHA256='__SHA256__'" in content
        assert 's|__SHA256__|$ENGINE_SHA256|' in content
        assert 'engine checksum mismatch - refusing to install' in content

    def test_listen_defaults_to_loopback(self, content):
        assert '127.0.0.1:11434' in content
        assert ('must stay on loopback unless '
                'knowledge.allow_network=true') in content

    def test_init_service_follows_init_system(self, content):
        assert 'case "$INIT" in' in content
        assert 'ollama.service' in content
        assert '/etc/init.d/ollama' in content

    def test_wrapper_never_executes_model_output(self, content):
        """The knowledge CLI prints suggestions; it never runs them."""
        wrapper = content.split(
            'run_privileged tee "$LFS/usr/bin/knowledge"')[1].split('\nWRAPPER\n')[0]
        assert 'eval' not in wrapper, \
            "knowledge wrapper must not eval model output"
        assert 'never auto-runs' in wrapper

    def test_root_owned_writes_go_through_run_privileged(self, content):
        """Nightly #61: builder.py runs every stage as the unprivileged
        build user (`sudo -u lfs`), so writes into the root-owned $LFS
        tree and chroot must use run_privileged like the sibling blfs
        stages.  The stage originally wrote bare `tar -xzf ... -C
        "$LFS/usr"` and died "Permission denied" the first time lg3d
        scheduled it.  That extraction is gone (see
        TestKnowledgeEngineNeverShips), but the helper contract is
        unchanged: every $LFS write, including the strip, is privileged."""
        assert 'run_privileged()' in content, \
            "stage must define the run_privileged helper"
        assert 'run_privileged rm -rf "${leftovers[@]}"' in content, \
            "stripping the engine out of the root-owned tree must be privileged"
        assert 'run_privileged tee "$LFS/usr/lib/knowledge/install-engine.sh"' in content, \
            "the on-demand installer must be written through tee"
        assert 'run_privileged chroot "$LFS"' in content, \
            "chroot must be privileged"
        # No bare redirect may write into the root-owned $LFS tree
        # (SC2024: sudo does not apply to shell redirections).
        for line in content.splitlines():
            stripped = line.strip()
            if stripped.startswith('#'):
                continue
            assert not re.search(r'(?<!tee )>\s*"\$LFS/(?!sources)', line), \
                f"bare redirect into root-owned $LFS: {stripped}"

    def test_shellcheck_clean(self):
        try:
            subprocess.run(['shellcheck', '--version'],
                           capture_output=True, check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            pytest.skip("shellcheck not installed")
        result = subprocess.run(['shellcheck', str(self.SCRIPT)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stdout


class TestKnowledgeEngineNeverShips:
    """Nightly #68/#69 built a 2856 MB / 2850 MB lg3d ISO that GitHub's
    release API rejected outright: "size must be less than 2147483648".

    The Ollama engine is what made it that big. blfs/28 unpacked a
    prebuilt tarball into $LFS/usr - ollama-linux-amd64.tgz v0.12.6 is
    1903757843 bytes on its own - and $LFS is simultaneously the live
    session's squashfs and the tree the installer copies onto the disk.
    The archive is already deflate-packed, so xz recovers almost nothing
    from it, and every image silently carried a multi-gigabyte inference
    runtime plus the weights it would pull.

    Running a local model is the operator's decision, so the contract is
    now: the image ships the assistant's integration (CLI wrapper, service
    files, provisioning one-shot) plus a pinned on-demand installer, and
    never the engine.  final/16 proves the absence on the finished rootfs.
    """

    SCRIPT = Path('blfs/28-knowledge.sh')
    VALIDATE = Path('final/16-validate-build.sh')

    # Terminators of the scripts blfs/28 embeds for the target.
    HEREDOCS = ('EOF', 'WRAPPER', 'UNIT', 'INITD', 'PROV', 'ENGINE')

    @pytest.fixture(scope='class')
    def content(self):
        return self.SCRIPT.read_text()

    @classmethod
    def _stage_code(cls, content):
        """blfs/28 without its comments and without the scripts it
        generates for the target.

        An assertion about the stage must not be satisfiable by the prose
        that explains the policy, nor by an installer whose curl/tar/
        enable lines are precisely what the stage itself may no longer
        run."""
        kept = []
        in_heredoc = False
        for line in content.splitlines():
            stripped = line.strip()
            if in_heredoc:
                if stripped in cls.HEREDOCS:
                    in_heredoc = False
                continue
            if not stripped or stripped.startswith('#'):
                continue
            if re.search(r"<<-?'?[A-Z]+'?", line):
                in_heredoc = True
                continue
            kept.append(line)
        return '\n'.join(kept)

    @staticmethod
    def _generated(content, opener, terminator):
        """The body of one embedded target script, tokens included."""
        return content.split(opener, 1)[1].split('\n%s\n' % terminator, 1)[0]

    def test_the_build_never_fetches_or_unpacks_the_engine(self, content):
        code = self._stage_code(content)
        for forbidden in ('curl', 'tar -xzf', 'wget', 'TARBALL'):
            assert forbidden not in code, \
                f"the build must not {forbidden} the engine into the image"
        assert '$LFS/sources/ollama' not in content, \
            "no engine archive may be staged in the build tree"

    def test_the_engine_is_stripped_from_a_resumed_or_restored_tree(self, content):
        """A $LFS restored from a pre-fix cache, or resumed with
        --resume-from, still holds the engine; leaving it there would put
        the ISO back over the ceiling with this stage reporting success."""
        for path in ('"$LFS/usr/bin/ollama"',
                     '"$LFS/usr/lib/ollama"',
                     '"$LFS/var/lib/ollama/models"'):
            assert path in content, f"{path} is not stripped from the image"
        assert 'run_privileged rm -rf "${leftovers[@]}"' in content
        assert 'the engine must not ship' in content, \
            "the stage must fail if the engine survived the strip"

    def test_the_installer_keeps_the_integrity_gates(self, content):
        """Moving the download to the target may not weaken it: same pin,
        same refusal before anything is unpacked."""
        installer = self._generated(
            content, 'install-engine.sh" >/dev/null\n', 'ENGINE')
        assert '"$(id -u)" -eq 0' in installer
        assert "SHA256='__SHA256__'" in installer
        assert "BUILD_ARCH='__BUILD_ARCH__'" in installer
        assert 'sha256sum --status -c -' in installer
        assert 'refusing to install' in installer
        assert 'tar -xzf "$TMP" -C /usr' in installer
        assert "trap 'rm -f \"$TMP\"' EXIT" in installer
        # busybox mktemp rejects a template whose X's are not trailing
        # (measured: GNU accepts /tmp/x-XXXXXX.tgz, busybox exits 1).
        assert 'mktemp /tmp/ollama-engine-XXXXXX)' in installer
        assert '$LFS' not in installer, \
            "the target installer must not reference the build tree"

    def test_services_ship_inert_until_the_engine_exists(self, content):
        """Enabling a daemon whose binary is absent buys a failed unit at
        every boot, so enabling is part of installing."""
        code = self._stage_code(content)
        assert 'multi-user.target.wants' not in code
        assert 'rcS.d/S60ollama' not in code
        assert 'rcS.d/S61knowledge-provision' not in code
        assert 'ConditionPathExists=/usr/bin/ollama' in content
        installer = self._generated(
            content, 'install-engine.sh" >/dev/null\n', 'ENGINE')
        assert 'systemctl enable --now ollama.service' in installer
        assert installer.count('rcS.d/S60ollama') == 1

    def test_build_time_provisioning_is_rejected(self, content):
        """Weights live in $LFS/var/lib/ollama/models, so baking them in
        would ship gigabytes exactly like the engine did."""
        assert 'die "provision_models=build-time is not supported' in content
        assert 'ollama-build.log' not in content
        assert 'df -Pk "$LFS"' not in content, \
            "the build-time disk preflight has no subject any more"
        assert 'model_size_kb' not in content

    @pytest.mark.parametrize('opener,terminator,tokens', [
        ('install-engine.sh" >/dev/null\n', 'ENGINE',
         ('__VERSION__', '__SHA256__', '__URL__', '__BUILD_ARCH__')),
        ('provision-models.sh" >/dev/null\n', 'PROV', ('__MODELS__',)),
    ])
    def test_generated_target_scripts_parse_as_posix_sh(self, content,
                                                        opener, terminator,
                                                        tokens, tmp_path):
        """These bodies only ever run on the target, where a syntax error
        is discovered by a user, not by a build log."""
        body = self._generated(content, opener, terminator)
        for token in tokens:
            body = body.replace(token, 'substituted')
        assert '__' not in body, 'a token was left unsubstituted'
        script = tmp_path / 'generated.sh'
        script.write_text(body)
        result = subprocess.run(['sh', '-n', str(script)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stderr

    def test_the_validator_proves_the_engine_is_absent_from_the_image(self):
        """final/16 is the net: blfs/28 strips, the validator fails the
        build if anything put the runtime back."""
        content = self.VALIDATE.read_text()
        assert 'no Ollama engine baked into the image' in content
        assert '/usr/bin/ollama /usr/lib/ollama /var/lib/ollama/models' in content
        assert 'log_fail "assistant engine would ship in the ISO' in content


class TestBLFSBookCommandGuardrails:
    """Wave 3 guardrails (audit finding F-07).

    Every package-building BLFS stage must use per-package BLFS book
    commands (build_<name>/build_commands_<name> dispatched by
    run_build) instead of relying solely on the generic meson/
    autotools/cmake auto-detection.  The generic build_pkg remains as
    a documented fallback for packages without a book page.
    """

    WAVE3_SCRIPTS = [
        'blfs/08a-build-blfs-libs.sh',
        'blfs/08b-build-xorg.sh',
        'blfs/08c-build-wayland.sh',
        'blfs/08d-build-display-manager.sh',
        'blfs/09a-build-xfce.sh',
        'blfs/09b-build-gnome.sh',
        'blfs/09c-build-kde.sh',
        'blfs/09d-build-lxqt.sh',
        'blfs/23-basic-networking.sh',
        'blfs/24-multimedia.sh',
        'blfs/25-server.sh',
        'blfs/26-printing-scanning.sh',
    ]

    def test_wave3_scripts_use_book_commands(self):
        """Every stage defines book_install, per-package book command
        functions, and dispatches them through run_build."""
        import re

        for script in self.WAVE3_SCRIPTS:
            content = Path(script).read_text()
            assert 'book_install()' in content, \
                f"{script} must define the book_install runner"
            assert re.search(r'^build_commands_\w+\(\)', content,
                             re.MULTILINE), \
                f"{script} has no per-package book command functions"
            assert 'declare -F "$fn"' in content, \
                f"{script} run_build must dispatch book functions"

    def test_wave3_scripts_keep_generic_fallback(self):
        """Packages without a book page must fall back to the generic
        build_pkg, which stays defined in every stage."""
        for script in self.WAVE3_SCRIPTS:
            content = Path(script).read_text()
            assert 'build_pkg()' in content, \
                f"{script} must keep the generic build_pkg fallback"


class TestNightly240XfceWindowingDeps:
    """Nightly #240: libxfce4windowing's --enable-x11 backend aborted with
    "dependencies missing: libwnck-3.0 >= 3.14, libdisplay-info >= 0.1.1",
    so every xfce-based leg died at the desktop stage.  No stage built
    libwnck, libdisplay-info or libdisplay-info's own hwdata dependency,
    even though all three tarballs ship in sources.list.
    """

    XFCE = Path('blfs/09a-build-xfce.sh')

    @staticmethod
    def _loop(content):
        match = re.search(
            r'for pkg in ([^;\n]+); do\n\s*run_build required "\$pkg"',
            content)
        assert match, 'xfce build-order loop not found'
        return match.group(1).split()

    @staticmethod
    def _fn(content, name):
        body = content[content.index(f'{name}() {{'):]
        return body[:body.index('\n}\n')]

    def test_windowing_deps_built_before_libxfce4windowing(self):
        order = self._loop(self.XFCE.read_text())
        for dep in ('hwdata', 'libdisplay-info', 'libwnck'):
            assert dep in order, f'{dep} missing from the xfce build order'
        windowing = order.index('libxfce4windowing')
        assert order.index('hwdata') < order.index('libdisplay-info') \
            < windowing, \
            'hwdata and libdisplay-info must precede libxfce4windowing (#240)'
        assert order.index('libwnck') < windowing, \
            'libwnck must precede libxfce4windowing (#240)'

    def test_windowing_deps_have_book_command_functions(self):
        content = self.XFCE.read_text()
        for fn in ('build_commands_hwdata', 'build_commands_libdisplay_info',
                   'build_commands_libwnck'):
            assert f'{fn}()' in content, f'{fn} missing from the xfce stage'
        # hwdata is a data package: configure then make install.
        hwdata = self._fn(content, 'build_commands_hwdata')
        assert '--disable-blacklist' in hwdata, \
            'hwdata must follow the book configure line'
        # libdisplay-info and libwnck are meson packages per the book.
        for pkg in ('libdisplay_info', 'libwnck'):
            body = self._fn(content, f'build_commands_{pkg}')
            assert 'meson setup' in body and 'ninja install' in body, \
                f'{pkg} must build with meson/ninja'


class TestNightly241XfceSessionIceauth:
    """Nightly #241: xfce4-session's configure aborted with "iceauth
    missing, please check your X11 installation", killing the desktop
    stage of every xfce-based leg.  No stage built iceauth and its
    tarball was in neither sources list, so the fix pins the source and
    builds the ICE authorisation utility in the xorg stage (08b), which
    runs before the desktop stage (09a).
    """

    XORG = Path('blfs/08b-build-xorg.sh')
    XFCE = Path('blfs/09a-build-xfce.sh')
    SOURCES = Path('packages/custom-sources.list')

    def test_iceauth_built_required_in_xorg_stage(self):
        content = self.XORG.read_text()
        assert 'run_build required iceauth' in content, \
            'iceauth must be built as a required xorg-stage package (#241)'
        # It must be an Xorg application (Phase 7), i.e. before the GTK
        # phase and long before the desktop stage that needs it.
        iceauth = content.find('run_build required iceauth')
        gtk3 = content.find('run_build required gtk3')
        assert iceauth != -1 and gtk3 != -1 and iceauth < gtk3, \
            'iceauth must be built with the Xorg applications (#241)'

    def test_iceauth_has_book_command_function(self):
        content = self.XORG.read_text()
        assert 'build_commands_iceauth()' in content, \
            'build_commands_iceauth missing from the xorg stage'
        body = content[content.index('build_commands_iceauth() {'):]
        body = body[:body.index('\n}\n')]
        assert './configure' in body and 'make install' in body, \
            'iceauth must use the standard Xorg-app autotools sequence'

    def test_iceauth_is_installed_probe_present(self):
        content = self.XORG.read_text()
        assert 'iceauth)            [ -x /usr/bin/iceauth ] ;;' in content \
            or re.search(r'iceauth\)\s*\[ -x /usr/bin/iceauth \]', content), \
            'is_installed must probe /usr/bin/iceauth (#241)'

    def test_iceauth_source_is_pinned(self):
        sources = (
            Path('packages/stable/12.4/sources.list').read_text()
            + self.SOURCES.read_text()
        )
        assert '/iceauth-' in sources, \
            'iceauth tarball must be pinned in a sources list (#241)'

    def test_xfce4_session_still_required(self):
        """Guard the regression the other way: xfce4-session stays a
        required desktop-stage package, so iceauth must be present."""
        content = self.XFCE.read_text()
        match = re.search(
            r'for pkg in ([^;\n]+); do\n\s*run_build required "\$pkg"',
            content)
        assert match and 'xfce4-session' in match.group(1).split(), \
            'xfce4-session must remain in the required xfce build order'


class TestInitSystemErrorPolicyGuardrails:
    """Guardrail tests for the wave 4 init-system remediation.

    The init stages (lfs/06a..06e) must follow the same strict error
    policy as the BLFS stages: a run_build wrapper that aborts on a
    required failure, no host-tool imports, a clean chroot environment,
    and required packages that resolve to a listed source tarball.
    """

    # Scripts that actually build packages (have an INNEREOF payload).
    BUILD_SCRIPTS = [
        'lfs/06a-init-system.sh',
        'lfs/06c-init-openrc.sh',
        'lfs/06d-init-runit.sh',
        'lfs/06e-init-s6.sh',
    ]

    # Every init-stage script, including the service abstraction layer.
    ALL_SCRIPTS = BUILD_SCRIPTS + ['lfs/06b-service-management.sh']

    def test_init_stages_define_error_policy(self):
        """Every init build stage defines and uses run_build."""
        for script in self.BUILD_SCRIPTS:
            content = Path(script).read_text()
            assert 'run_build()' in content, \
                f"{script} must define the run_build policy wrapper"
            assert 'aborting stage' in content, \
                f"{script} must abort on required package failure"
            assert ('run_build required' in content or
                    'run_build optional' in content), \
                f"{script} must classify packages via run_build"

    def test_init_stages_have_no_build_masking(self):
        """No build_pkg call may be masked and missing sources must
        fail the build."""
        import re

        masked_re = re.compile(r'build_pkg\s[^\n]*\|\|')
        for script in self.BUILD_SCRIPTS:
            content = Path(script).read_text()
            assert not masked_re.search(content), \
                f"{script} masks package build failures"
            assert 'Source archive missing for $pkg; skipping' \
                not in content, \
                f"{script} silently skips missing source archives"

    def test_init_stages_do_not_import_host_tools(self):
        """Init stages must not copy host binaries into the target
        (audit finding F-05)."""
        for script in self.ALL_SCRIPTS:
            content = Path(script).read_text()
            assert 'copy_tool_with_libs' not in content, \
                f"{script} still imports host tools"
            assert '/tools/bin' not in content, \
                f"{script} still references the removed /tools tree"

    def test_init_stages_run_chroot_with_clean_env(self):
        """The chroot invocation must wipe the host environment."""
        for script in self.ALL_SCRIPTS:
            content = Path(script).read_text()
            assert 'chroot "$LFS" /usr/bin/env -i' in content, \
                f"{script} must run the inner script with env -i"

    def test_init_required_packages_have_sources(self):
        """Every required init package must resolve to a downloadable tarball.

        packages/stable/12.4/sources.list is only the snapshot of the
        official wget-lists; builder.py applies packages/custom-sources.list
        on top of it, and that override file is the sole home of the init
        systems the books do not carry (openrc, runit and the whole s6
        stack).  Checking the snapshot alone made every one of them look
        unsourced the moment lfs/06c-06e classified them as required.

        Names are compared after builder._archive_filename(), because a
        GitHub refs/tags URL is stored as <repo>-<tag>.tar.gz: matching the
        raw URL would let the OpenRC pin through as a bare "0.63.3.tar.gz",
        which no find_archive glob can ever resolve.
        """
        import re
        from builder import _archive_filename

        names = []
        for list_file in ('packages/stable/12.4/sources.list',
                          'packages/custom-sources.list'):
            for line in Path(list_file).read_text().splitlines():
                line = line.strip()
                if line and not line.startswith('#'):
                    names.append(_archive_filename(line))
        # Newline-anchored, the same way the old check anchored on the "/"
        # of the URL path: "s6" must not be satisfied by "s6-rc-...".
        blob = '\n' + '\n'.join(names)
        call_re = re.compile(r'run_build\s+required\s+(\S+)')

        for script in self.BUILD_SCRIPTS:
            content = Path(script).read_text()
            for pkg in set(call_re.findall(content)):
                found = (f"\n{pkg}-" in blob or f"\n{pkg}." in blob)
                assert found, \
                    f"{script}: required package {pkg} has no source in " \
                    f"packages/stable/12.4/sources.list or " \
                    f"packages/custom-sources.list"

    def test_shellcheck_on_init_scripts(self):
        """shellcheck must be clean on the outer scripts and on the
        inner heredoc payloads of every init build stage."""
        import re

        try:
            subprocess.run(['shellcheck', '--version'],
                           capture_output=True, check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            pytest.skip("shellcheck not installed")

        inner_re = re.compile(
            r"cat <<'INNEREOF' \| run_privileged tee.*?\n(.*?)^INNEREOF$",
            re.DOTALL | re.MULTILINE)

        for script in self.ALL_SCRIPTS:
            result = subprocess.run(
                ['shellcheck', script],
                capture_output=True,
                text=True
            )
            assert result.returncode == 0, \
                f"shellcheck failed on {script}:\n{result.stdout}"

        for script in self.BUILD_SCRIPTS:
            content = Path(script).read_text()
            match = inner_re.search(content)
            assert match, f"{script} has no INNEREOF heredoc"
            with tempfile.NamedTemporaryFile(
                    mode='w', suffix='.sh', delete=False) as tmp:
                tmp.write(match.group(1))
                tmp_path = tmp.name
            try:
                result = subprocess.run(
                    ['shellcheck', tmp_path],
                    capture_output=True,
                    text=True
                )
                assert result.returncode == 0, \
                    f"shellcheck failed on inner payload of " \
                    f"{script}:\n{result.stdout}"
            finally:
                os.unlink(tmp_path)


class TestNightly223StageGuardrails:
    """Guardrails for the Nightly #223 all-profile failure classes.

    Run #223 lost all thirteen jobs to four independent defects.  It was
    also the first nightly to actually restore the base prefix cache --
    build-base-cache only published its first prefix some 17 h earlier --
    so two of the four had been latent in the resume path since the day
    it was written:

    * xorg-server's meson defaults secure-rpc to true and aborts with
      "secure-rpc requested, but neither libtirpc or libc RPC support
      were found".  libtirpc was built only by basic-networking, which
      builder.py schedules *after* xorg -- the inverse of the book, where
      chapter IV (Networking) precedes chapter VI (Graphical Components).
      Eight desktop profiles died there.
    * builder.py's prepare_environment() recreated <output>/tools on
      every invocation, so a --resume-from init-system run that skips
      lfs-system (the only "rm -rf /tools") reached validate with an
      empty /tools and failed "system is not standalone".  Three jobs.
    * host/03 created build-release.img under sudo and the QEMU smoke
      test, running as the runner user, could not open it read-write.
      One job, thrown away after a complete successful build.
    * libffi installed into /usr/lib/../lib64 on aarch64, which is not on
      the loader's default search path, so CPython's build-time _ctypes
      import failed and "make install" died on the module CPython had
      just deleted.  One job.
    """

    XORG = Path('blfs/08b-build-xorg.sh')
    BASICNET = Path('blfs/23-basic-networking.sh')
    LFS_SYSTEM = Path('lfs/05b-build-lfs-system.sh')
    DISK_IMAGE = Path('host/03-create-disk-image.sh')
    VALIDATE = Path('final/16-validate-build.sh')
    SOURCES = Path('packages/custom-sources.list')
    BOOK_SOURCES = Path('packages/stable/12.4/sources.list')
    NIGHTLY = Path('.github/workflows/nightly.yml')
    WEEKLY = Path('.github/workflows/weekly-full.yml')

    @staticmethod
    def _build_pos(content, mode, pkg):
        match = re.search(rf'^run_build {mode} {re.escape(pkg)}\b',
                          content, re.MULTILINE)
        return match.start() if match else -1

    def test_libtirpc_precedes_xorg_server(self):
        """The book lists libtirpc as a Recommended xorg-server
        dependency and builds it two chapters earlier; this repository
        schedules basic-networking after xorg, so the xorg stage has to
        build the library itself."""
        content = self.XORG.read_text()
        tirpc = self._build_pos(content, 'required', 'libtirpc')
        server = self._build_pos(content, 'required', 'xorg-server')
        assert tirpc != -1, "libtirpc build missing from the xorg stage"
        assert server != -1, "xorg-server build missing from the stage"
        assert tirpc < server, \
            "libtirpc must be built before xorg-server (Nightly #223)"
        # Exactly one build site: a second, later call would satisfy the
        # ordering assertion while the first one still ran too late.
        assert content.count('run_build required libtirpc') == 1

    def test_xorg_stage_ships_the_book_libtirpc_commands(self):
        """The early build must be the book build, and is_installed must
        guard it so a system that already has the library skips it."""
        content = self.XORG.read_text()
        assert 'build_libtirpc()' in content
        body = content[content.index('build_commands_libtirpc()'):]
        body = body[:body.index('\n}\n')]
        for flag in ('--prefix=/usr', '--sysconfdir=/etc',
                     '--disable-static', '--disable-gssapi'):
            assert flag in body, f"libtirpc configure lost {flag}"
        assert re.search(r'^\s+libtirpc\).*have_pc libtirpc',
                         content, re.MULTILINE), \
            "is_installed must guard libtirpc on its pkg-config module"

    def test_basic_networking_still_skips_an_installed_libtirpc(self):
        """The duplicate build is only a no-op because stage 23 guards on
        the same pkg-config module; dropping that guard would rebuild the
        library on every desktop profile as well."""
        content = self.BASICNET.read_text()
        assert re.search(r'^\s+libtirpc\)\s*have_pc libtirpc',
                         content, re.MULTILINE)
        assert self._build_pos(content, 'required', 'libtirpc') != -1, \
            "nfs-utils still needs libtirpc built by basic-networking"

    def test_custom_sources_do_not_downgrade_xorg_server(self):
        """A custom pin overrides the book version, so a stale one moves
        the xorg stage off-book.  21.1.16 did exactly that while the
        BLFS 12.4 book and its wget-list both build 21.1.18."""
        pattern = r'xorg-server-(\d+\.\d+\.\d+)\.tar\.xz'
        book = re.findall(pattern, self.BOOK_SOURCES.read_text())
        custom = re.findall(pattern, self.SOURCES.read_text())
        assert book, 'the book list must carry xorg-server'
        effective = custom[-1] if custom else book[0]
        assert effective == book[0], \
            f'effective xorg-server {effective} is not the book {book[0]}'

    def test_xorg_server_tearfree_patch_matches_the_pinned_version(self):
        """The patch is optional in the book and therefore absent from the
        official wget-list; 08b applies it whenever it shipped, so the pin
        and the tarball must stay in lockstep."""
        sources = self.SOURCES.read_text()
        patch = re.search(
            r'xorg-server-(\d+\.\d+\.\d+)-tearfree_backport-\d+\.patch',
            sources)
        tarball = re.search(r'xorg-server-(\d+\.\d+\.\d+)\.tar\.xz',
                            sources)
        assert patch, 'the tearfree_backport patch is not pinned'
        assert tarball and tarball.group(1) == patch.group(1), \
            'the tearfree patch must match the pinned xorg-server version'
        assert 'xorg-server-*-tearfree_backport-*.patch' \
            in self.XORG.read_text()

    def test_every_tools_consumer_creates_the_directory_itself(self):
        """builder.py no longer mkdirs <output>/tools, so each stage that
        writes into the temporary toolchain prefix must create it.  This
        is the premise that makes the resume-path fix safe."""
        assert 'mkdir -pv "$LFS/tools"' in \
            Path('host/02-prepare-host.sh').read_text()
        assert 'mkdir -pv "$LFS"/tools' in \
            Path('host/04-build-toolchain.sh').read_text()
        assert 'mkdir -p "$LFS/tools/lib"' in \
            Path('lfs/05a-build-lfs-basic.sh').read_text()

    def test_lfs_system_removes_tools_and_validate_gates_on_it(self):
        """The only rm -rf /tools lives in lfs-system, and validate is
        what turns a leftover into a hard failure (LFS book 8.84)."""
        assert 'rm -rf /tools' in self.LFS_SYSTEM.read_text()
        content = self.VALIDATE.read_text()
        assert 'if [ -d "$LFS/tools" ]; then' in content
        assert 'system is not standalone' in content

    def test_disk_image_is_handed_back_to_the_invoking_user(self):
        """The dd runs under sudo but writes a plain file; only the loop
        device operations need privileges.  Leaving the artifact
        root-owned 0644 is what made QEMU's read-write -drive fail."""
        content = self.DISK_IMAGE.read_text()
        dd = content.index('dd if=/dev/zero of="$IMAGE_FILE"')
        chown = content.find('chown "$(id -u):$(id -g)" "$IMAGE_FILE"')
        loop = content.index('losetup --find --show')
        assert chown != -1, \
            'host/03 must chown the image back to the invoking user'
        assert dd < chown < loop, \
            'the chown belongs between the dd and the loop setup'

    def test_smoke_test_step_can_open_the_disk_image(self):
        """Both scheduled workflows boot build-release.img as the runner
        user while the build ran as lfs, so the mode has to be loosened
        first.  Elevating the whole script instead would also flip its
        /dev/kvm probe onto an accel path nothing has exercised."""
        for workflow in (self.NIGHTLY, self.WEEKLY):
            content = workflow.read_text()
            chmod = content.find(
                'sudo chmod a+rw /tmp/lfs-build/build-release.img')
            smoke = content.find('bash tools/qemu-boot-smoke.sh '
                                 '/tmp/lfs-build/build-release.img')
            assert chmod != -1, f'{workflow} never unlocks the disk image'
            assert smoke != -1, f'{workflow} no longer boots the image'
            assert chmod < smoke, \
                f'{workflow} must chmod the image before booting it'

    def test_libffi_disables_the_multi_os_directory(self):
        """On aarch64 gcc prints "../lib64", so libffi's default put
        libffi.so.8 in /usr/lib64 -- not on the loader's search path,
        with /etc/ld.so.conf deliberately empty.  x86_64 only escaped it
        because the chapter-8 gcc build seds m64=lib64 into m64=lib."""
        content = self.LFS_SYSTEM.read_text()
        start = content.index('    libffi)\n')
        block = content[start:content.index('    python)\n', start)]
        assert '--disable-multi-os-directory' in block, \
            'libffi must install into /usr/lib on every architecture'
        assert '--disable-static' in block
        assert '--with-gcc-arch=native' in block


class TestNightly227StageGuardrails:
    """Nightly #227 failed every one of its thirteen jobs.

    Four independent defects, each unmasked by the previous nightly's fix
    letting the builds get further:

    * polkit aborted seven desktop/systemd jobs on an invalid meson
      session_tracking value,
    * the chapter-8 gcc rebuild left aarch64 installing into /usr/lib64,
      so gnutls could not see the nettle built moments earlier,
    * the nightly matrix crossed the arm64 profile with x86_64, booting
      an aarch64 kernel under qemu-system-x86_64,
    * the initramfs probed the root device exactly once, losing a race
      against asynchronous block-device enumeration under TCG.
    """

    DISPLAY_MANAGER = Path('blfs/08d-build-display-manager.sh')
    LFS_SYSTEM = Path('lfs/05b-build-lfs-system.sh')
    INITRAMFS = Path('final/12-create-initramfs.sh')
    NIGHTLY = Path('.github/workflows/nightly.yml')

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    def test_polkit_never_requests_session_tracking_none(self):
        """polkit's session_tracking only accepts logind, elogind or
        ConsoleKit.

        The stage defaulted to "none" - a value NetworkManager accepts
        but polkit does not - so meson aborted with 'Value "none" ... is
        not one of the choices'.  polkit is a required package, so the
        whole display-manager stage died with it, taking gnome, kde,
        lxqt, xfce/systemd, java-dev, audio-studio and full along
        (Nightly #227).  Omitting the flag - the #227 workaround - is no
        longer an option either: polkit 126 defaults to logind and makes
        libsystemd a hard requirement, so Nightly #230 replaced it with
        an explicit provider choice driven by the init system.
        """
        code = self._code(self.DISPLAY_MANAGER.read_text())
        assert 'session_tracking=none' not in code, \
            'polkit rejects session_tracking=none'
        assert 'tracking=none' not in code, \
            'the invalid polkit default must stay removed'
        fn = code.split('build_commands_polkit() {', 1)[1]
        fn = fn.split('\n}\n', 1)[0]
        assert 'session_tracking=logind' in fn
        assert 'session_tracking=elogind' in fn
        assert 'session_tracking=ConsoleKit' in fn, \
            'ConsoleKit is the only provider needing no session manager'
        # Empty-array expansion has to survive the inner script's set -u.
        assert '${tracking_args[@]+"${tracking_args[@]}"}' in fn, \
            'an unset tracking_args would trip set -u in the chroot'

    def test_chapter8_gcc_normalizes_lib64_on_aarch64(self):
        """The in-chroot gcc rebuild must normalize lib64 for aarch64.

        host/04-build-toolchain.sh already seds t-aarch64-linux, but the
        chapter-8 rebuild in 05b - the compiler every later BLFS package
        uses - only carried the x86_64 branch.  On the native arm64
        runner that left -print-multi-os-directory reporting ../lib64,
        so nettle installed into /usr/lib64 while pkgconf (built with
        --prefix=/usr alone) only searches /usr/lib/pkgconfig.  gnutls
        then aborted the server stage with "Libnettle 3.6 was not found"
        seconds after nettle reported success (Nightly #227).
        """
        content = self.LFS_SYSTEM.read_text()
        start = content.index('    gcc)\n')
        block = content[start:content.index('    ncurses)\n', start)]
        assert "sed -e '/m64=/s/lib64/lib/'" in block, \
            'x86_64 lib64 -> lib normalization must stay'
        assert "sed -e '/mabi.lp64=/s/lib64/lib/'" in block, \
            'aarch64 lib64 -> lib normalization missing from chapter 8'
        assert 'gcc/config/aarch64/t-aarch64-linux' in block
        assert 'aarch64)' in block

    def test_nightly_matrix_does_not_cross_arm64_with_x86_64(self):
        """The arm64 profile may only appear on the aarch64 cell.

        ProfileManager pins arm64 to architecture=aarch64 and
        cross_compile=True whatever --arch says, so listing arm64 in the
        base profile array produced a spurious arm64/sysvinit/x86_64 job
        that skipped "Install ARM64 cross tools" (gated on arch ==
        'aarch64') yet still ran the boot smoke test (gated on arch ==
        'x86_64'), panicking an aarch64 kernel under qemu-system-x86_64
        (Nightly #227).  Only the include entry may supply arm64.
        """
        content = self.NIGHTLY.read_text()
        matrix = content.split('matrix:', 1)[1].split('include:', 1)[0]
        profiles = re.search(r'^\s*profile:\s*\[(.*?)\]', matrix,
                             re.MULTILINE)
        assert profiles, 'the nightly base matrix must list profiles'
        names = [p.strip() for p in profiles.group(1).split(',')]
        assert names, 'the base profile list came out empty'
        assert 'arm64' not in names, \
            'arm64 in the base matrix creates an arm64 x x86_64 job'
        # The real arm64 coverage still exists, on the native arm runner.
        include = content.split('include:', 1)[1]
        assert re.search(r'-\s*profile:\s*arm64\s*\n\s*arch:\s*aarch64',
                         include), \
            'the arm64/aarch64 include entry must stay'
        assert "matrix.arch == 'aarch64' && 'ubuntu-24.04-arm'" in content

    def test_initramfs_waits_for_the_root_device(self):
        """The init script must poll for the root node, not probe once.

        devtmpfs is mounted at the top of /init, but PCI/AHCI/virtio-blk
        probing is asynchronous and /dev/sdX can appear seconds later -
        far later under TCG, which is what the smoke test falls back to
        when the runner exposes no /dev/kvm.  The single [ -b ] test
        raced ahead of the probe and dropped to a shell with "Root
        device not found", failing the gate even though the kernel
        config fixed in #224 was enumerating the disk correctly
        (Nightly #227).
        """
        content = self.INITRAMFS.read_text()
        init = content.split("<<'EOF'", 1)[1].split('\nEOF\n', 1)[0]
        assert 'wait_for_dev()' in init, \
            'the init script needs a polling helper'
        helper = init.split('wait_for_dev() {', 1)[1].split('\n}\n', 1)[0]
        assert 'sleep 1' in helper, \
            'busybox fractional sleep needs CONFIG_FEATURE_FANCY_SLEEP'
        classic = init.split('# Classic single-root mode', 1)[1]
        assert 'wait_for_dev "$ROOT_DEV"' in classic
        assert classic.index('wait_for_dev') < \
            classic.index('Root device not found'), \
            'the wait must happen before giving up on the root device'
        assert 'Mounting root:' in classic, \
            'qemu-boot-smoke.sh greps for this userspace marker'

    def test_initramfs_fallback_probes_root_before_swap(self):
        """The fallback list must try partition 3 before partition 2.

        host/03-create-disk-image.sh lays the image out as p1=ESP,
        p2=swap, p3=root, so leading with /dev/sda2 tried to mount the
        swap partition - the same mistake already corrected in
        tools/qemu-boot-smoke.sh, whose ROOT_DEV default is /dev/sda3.

        /dev/sr0 is expected to lead ahead of the disk candidates: both
        ISO images keep live.squashfs on the boot media, and on aarch64
        CONFIG_CMDLINE_FORCE bakes root=/dev/mmcblk0p2 into the kernel,
        so the root= the ISO's GRUB passes never reaches the initramfs
        at all and probing the optical device is the only way that image
        finds its own squashfs.

        The loop is selected by content rather than by position.  The
        arch-aware static-busybox probe added for the arm64 installer ISO
        is also spelled `for candidate in ...; do`, and matching the
        first occurrence silently asserted against a list of $LFS paths
        that contains no device node at all.
        """
        content = self.INITRAMFS.read_text()
        loops = re.findall(r'for candidate in ([^;]*?); do', content,
                           re.DOTALL)
        root_loops = [body for body in loops if '/dev/' in body]
        assert len(root_loops) == 1, \
            f'expected one root-device fallback loop, got {len(root_loops)}'
        candidates = re.findall(r'/dev/\w+', root_loops[0])
        assert candidates, 'the fallback loop lists no candidates'
        assert candidates[0] == '/dev/sr0', \
            f'the boot media carries the squashfs, so it must be probed '\
            f'first; got {candidates[0]}'
        disks = [c for c in candidates if c != '/dev/sr0']
        assert disks[0] in ('/dev/sda3', '/dev/vda3',
                            '/dev/nvme0n1p3'), \
            f'fallback must lead with a root partition, got {disks[0]}'
        assert candidates.index('/dev/sda3') < candidates.index('/dev/sda2'), \
            'p3 is the root filesystem; p2 is swap'


class TestNightly230StageGuardrails:
    """Nightly #230: audio-studio and six more desktop profiles died.

    Three independent defects, each one masked by the previous nightly's
    fix letting the builds get a little further:

    * lfs/06a passed four meson options systemd 257.8 renamed or dropped,
      so setup aborted with 'Option "wheel-group" value wheel is not
      boolean' - and build_pkg still printed "[SUCCESS] systemd
      installed", because run_build calls it from an "if" condition where
      set -e is suspended.  The systemd profiles therefore ran without an
      init system and without libsystemd,
    * polkit 126 dropped session_tracking=none and defaults to logind,
      which turns libsystemd into a hard requirement, so #227's "omit the
      flag" workaround became 'Dependency "libsystemd" not found' on every
      profile - systemd included, since its build had silently failed,
    * elogind, the session manager the System V book builds for polkit,
      and Linux-PAM, which lightdm's configure hard-requires with
      AC_MSG_ERROR(PAM not found), both shipped in sources.list but were
      built by no stage.
    """

    INIT_SYSTEM = Path('lfs/06a-init-system.sh')
    DISPLAY_MANAGER = Path('blfs/08d-build-display-manager.sh')
    BASICNET = Path('blfs/23-basic-networking.sh')
    # docs/books/ is gitignored, so the book is only vendored on a
    # developer checkout.  Every cross-check below is conditional: CI
    # falls back to the literal assertions instead of failing on a
    # missing corpus.
    PAM_BOOK = Path('docs/books/postlfs/linux-pam.html')
    POLKIT_BOOK = Path('docs/books/postlfs/polkit.html')

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    @staticmethod
    def _fn(content, name):
        """Return the source of a shell function definition."""
        body = content[content.index(f'{name}() {{'):]
        return body[:body.index('\n}\n')]

    @staticmethod
    def _build_pos(content, mode, pkg):
        """Offset of a run_build call, whatever its indentation or flags.

        elogind sits inside the "not systemd" branch and is indented, so
        the anchor cannot be pinned to column zero the way Nightly #213's
        helper does.
        """
        match = re.search(rf'^\s*run_build {mode} {re.escape(pkg)}\b',
                          content, re.MULTILINE)
        return match.start() if match else -1

    def test_systemd_options_match_the_257_8_schema(self):
        """Every option passed to systemd must exist in 257.8 and take
        the value type its schema declares.

        wheel-group and adm-group are booleans, so the string "wheel"
        aborted setup; admin-group and cgroup-controller do not exist at
        all (cgroup-controller is an elogind option); man and polkit are
        features whose =true turns a missing dependency into a hard
        error - xsltproc arrives with blfs-libs and polkit-gobject-1 with
        display-manager, three and five stages later.
        """
        code = self._code(self.INIT_SYSTEM.read_text())
        block = code.split('run_build required systemd \\', 1)[1]
        block = block.split('\n\n', 1)[0]
        for gone in ('default-hierarchy', 'cgroup-controller',
                     'admin-group', 'wheel-group=wheel', 'man=true',
                     'polkit=true', 'homed=false'):
            assert gone not in block, \
                f'systemd 257.8 does not accept -D{gone}'
        for want in ('-Dmode=release', '-Dadm-group=true',
                     '-Dwheel-group=true', '-Dman=disabled',
                     '-Dhtml=disabled', '-Dpolkit=disabled',
                     '-Dhomed=disabled', '-Dlz4=enabled',
                     '-Dzstd=enabled'):
            assert want in block, f'systemd lost {want}'

    def test_build_pkg_reports_failure_instead_of_success(self):
        """A failed meson/ninja must never reach log_success.

        run_build calls build_pkg from an "if" condition, which suspends
        set -e for the whole call: Nightly #230 printed "[SUCCESS]
        systemd installed" right after meson aborted, and the missing
        libsystemd only surfaced an hour and a half later when polkit
        killed the display-manager stage.  This is the same masking 08a
        stopped doing after Nightly #213.
        """
        for script in (self.INIT_SYSTEM, self.DISPLAY_MANAGER):
            fn = self._fn(self._code(script.read_text()), 'build_pkg')
            assert 'rc=0' in fn, f'{script} build_pkg tracks no failure'
            assert '|| rc=1' in fn, f'{script} does not capture failures'
            check = 'if [ "$rc" -ne 0 ]; then'
            assert check in fn, f'{script} never inspects the failure flag'
            assert fn.index(check) < fn.index('log_success'), \
                f'{script} logs success without checking the build'
            # Every build command has to sit inside a chain: a bare
            # statement cannot fail the function while set -e is off.
            for line in fn.splitlines():
                stripped = line.strip()
                if stripped.startswith(('meson setup', 'ninja', './configure',
                                        './autogen.sh', 'make')):
                    assert stripped.endswith(('&&', '|| rc=1')), \
                        f'{script} has an unguarded build command: {stripped}'

    def test_display_manager_builds_pam_and_elogind_before_polkit(self):
        """polkit needs a session tracking provider, and every provider
        but ConsoleKit needs a library that only elogind or systemd
        installs.  lightdm needs Linux-PAM, elogind builds pam_elogind
        only when libpam is present, and polkit's default authfw=pam
        asserts on cc.find_library('pam') - so PAM comes first.
        """
        content = self.DISPLAY_MANAGER.read_text()
        duktape = self._build_pos(content, 'required', 'duktape')
        pam = self._build_pos(content, 'required', 'linux-pam')
        elogind = self._build_pos(content, 'required', 'elogind')
        polkit = self._build_pos(content, 'required', 'polkit')
        lightdm = self._build_pos(content, 'required', 'lightdm')
        assert -1 not in (duktape, pam, elogind, polkit, lightdm), \
            'a required display-manager package lost its run_build call'
        assert duktape < pam < elogind < polkit < lightdm, \
            'PAM and elogind must be installed before polkit (#230)'
        # elogind only runs when systemd is not the init system: systemd
        # already provides logind, and two session managers would fight
        # over the same D-Bus name.
        branch = content.rindex('if [', 0, elogind)
        assert '!= "systemd"' in content[branch:elogind], \
            'elogind must stay inside the non-systemd branch'
        # One build site each, so a second later call cannot satisfy the
        # ordering assertion while the first one still runs too late.
        assert content.count('run_build required linux-pam') == 1
        assert content.count('run_build required elogind') == 1
        assert 'build_commands_linux_pam()' in content
        assert 'build_commands_elogind()' in content
        assert re.search(r'^\s+linux-pam\).*have_pc pam', content,
                         re.MULTILINE), \
            'is_installed must detect Linux-PAM'
        assert re.search(r'^\s+elogind\).*have_pc libelogind', content,
                         re.MULTILINE), \
            'is_installed must detect elogind through libelogind.pc'

    def test_display_manager_builds_itstool_before_lightdm(self):
        """lightdm 1.32.0 drives its documentation build through itstool
        and configure aborts with "itstool not found" when the tool is
        missing, so every desktop profile dies at the display-manager
        stage (Nightly #239).  The tarball ships in sources.list but no
        stage built it, so itstool must be installed before lightdm,
        following the BLFS pst/itstool page.
        """
        content = self.DISPLAY_MANAGER.read_text()
        libxklavier = self._build_pos(content, 'required', 'libxklavier')
        itstool = self._build_pos(content, 'required', 'itstool')
        lightdm = self._build_pos(content, 'required', 'lightdm')
        assert -1 not in (libxklavier, itstool, lightdm), \
            'a required display-manager package lost its run_build call'
        assert libxklavier < itstool < lightdm, \
            'itstool must be installed before lightdm (#239)'
        assert content.count('run_build required itstool') == 1
        body = self._fn(self._code(content), 'build_commands_itstool')
        # The book fixes Python-3.12 raw-string regexes before building.
        assert 're.sub(r' in body and 're.compile(r' in body, \
            'the Python-3.12 compatibility sed is missing'
        assert 'PYTHON=/usr/bin/python3 ./configure --prefix=/usr' in body, \
            'itstool must be configured with the book PYTHON override'
        assert re.search(r'^\s+itstool\).*-x /usr/bin/itstool', content,
                         re.MULTILINE), \
            'is_installed must detect itstool'

    def test_linux_pam_installs_the_book_pam_d_stacks(self):
        """PAM fails closed: the book's restrictive /etc/pam.d/other
        denies every PAM-aware program that has no stack of its own, so
        the generic system-* files have to be created with the library.
        """
        content = self.DISPLAY_MANAGER.read_text()
        body = self._fn(content, 'build_commands_linux_pam')
        for flag in ('--prefix=/usr', '--buildtype=release',
                     '-D docs=disabled', 'ninja install'):
            assert flag in body, f'Linux-PAM meson lost {flag}'
        post = self._fn(content, 'linux_pam_post_install')
        assert 'install -dm755 /etc/pam.d' in post
        for pam_file in ('system-account', 'system-auth', 'system-session',
                         'system-password', 'other'):
            assert f'/etc/pam.d/{pam_file}' in post, \
                f'the book mandates /etc/pam.d/{pam_file}'
        # Created only when missing: 15-security-hardening rewrites
        # system-password with pam_pwquality and a stage re-run must not
        # clobber that.
        assert post.count('if [ ! -f /etc/pam.d/') == 5, \
            'every pam.d stack must be created idempotently'

    def test_pam_setuid_helper_keeps_the_name_pam_builds(self):
        """The helper pam_unix installs is unix_chkpwd, not unix_checkpwd.

        Nightly #232 chmod'ed the invented name; chmod failed, and because
        run_build calls build_commands_linux_pam from an "if" condition -
        where set -e is suspended - the failed chmod became the function's
        own status.  A fully installed PAM was therefore reported as a
        failed required package and aborted the display-manager stage for
        all eight desktop profiles, which is also why no ISO was published.

        The guardrail written for #230 asserted the very same misspelling
        as the script, so the suite stayed green while the build died: a
        literal copied from the code under test cannot catch a typo in it.
        This version is checked against the book page whenever the book is
        vendored, and bans the misspelling repo-wide.
        """
        body = self._fn(self.DISPLAY_MANAGER.read_text(),
                        'build_commands_linux_pam')
        assert 'chmod -v 4755 /usr/sbin/unix_chkpwd' in body, \
            'pam_unix cannot verify a password without the setuid helper'
        if self.PAM_BOOK.exists():
            book = self.PAM_BOOK.read_text(errors='replace')
            assert re.search(r'chmod[^<]*unix_chkpwd', book), \
                'the book changed its PAM setuid helper command'
            assert 'checkpwd' not in book, \
                'unix_checkpwd is not a name the book ever uses'
        stages = sorted(script for d in ('blfs', 'lfs', 'final', 'host')
                        for script in Path(d).glob('*.sh'))
        assert stages, 'no stage script found; wrong working directory'
        for script in stages:
            # Comments are stripped so 08d can keep explaining why the
            # odd-looking name is the correct one; a command cannot hide.
            code = self._code(script.read_text(errors='replace'))
            assert 'checkpwd' not in code, \
                f'{script} reintroduced the unix_checkpwd typo'

    def test_pam_does_not_fake_a_systemd_installation(self):
        """pam_namespace.service lands in the default systemd unit
        directory even on a System V system, which would flip every
        downstream "[ -d /usr/lib/systemd/system ]" probe - HAVE_SYSTEMD
        here and in 09a-09d - to true.  The book removes the stray tree,
        but under systemd that directory belongs to systemd itself.
        """
        post = self._fn(self.DISPLAY_MANAGER.read_text(),
                        'linux_pam_post_install')
        assert 'pam_namespace.service' in post
        assert '[ "$INIT_SYSTEM" != systemd ]' in post, \
            'the cleanup must be gated on the init system'
        assert 'rm -f /usr/lib/systemd/system/pam_namespace.service' in post
        assert 'rm -rf /usr/lib/systemd' not in post, \
            'a systemd profile must keep its own unit directory'

    def test_elogind_registers_sessions_through_pam(self):
        """general/elogind "Configuring elogind": without the PAM stack
        elogind never sees a session, so polkit has nothing to authorise.
        """
        content = self.DISPLAY_MANAGER.read_text()
        post = self._fn(content, 'elogind_post_install')
        assert 'cat >> /etc/pam.d/system-session' in post
        assert 'pam_elogind.so' in post
        assert '/etc/pam.d/elogind-user' in post
        assert 'grep -q pam_elogind /etc/pam.d/system-session' in post, \
            'a stage re-run must not append the elogind stack twice'
        # The book's elogind commands, minus the offline DocBook XSL man
        # pages that aborted gtk3 (#224) and polkit (#227).
        body = self._fn(content, 'build_commands_elogind')
        for flag in ('-D cgroup-controller=elogind', '-D dev-kvm-mode=0660',
                     '-D dbuspolicydir=/etc/dbus-1/system.d', '-D man=false'):
            assert flag in body, f'elogind meson lost {flag}'
        assert 'ln -sfv libelogind.pc /usr/lib/pkgconfig/libsystemd.pc' \
            in body, 'polkit resolves the elogind provider as libsystemd'

    def test_elogind_is_probed_through_its_real_pkgconfig_module(self):
        """elogind installs libelogind.pc only, so probing the bare
        "elogind" module never matched: accountsservice silently lost
        elogind support and NetworkManager stayed on
        session_tracking=none even where elogind had been built.
        """
        dm = self.DISPLAY_MANAGER.read_text()
        net = self.BASICNET.read_text()
        assert 'have_pc libelogind' in dm
        assert 'pkg-config --exists libelogind' in dm
        assert 'have_pc libelogind' in net
        assert 'have_pc elogind;' not in net, \
            'the bare elogind module name never resolves'
        assert re.search(r'^\s+accountsservice\)', dm, re.MULTILINE)
        fn = self._fn(dm, 'build_commands_accountsservice')
        assert 'libelogind' in fn, \
            'accountsservice must detect elogind through libelogind.pc'

    def test_accountsservice_survives_gcc_14_implicit_declarations(self):
        """GCC 14 promotes -Wimplicit-function-declaration to a hard error.

        accountsservice's bundled mocklibc subproject calls print_indent()
        in netgroup-debug.c with no forward declaration, so
        build-rootfs-cache #23 died at [20/109] with 'ninja: build stopped:
        subcommand failed' and the required flag turned that into
        'Required package accountsservice failed - aborting stage'.  c_args
        is a meson base option, so passing it to setup reaches the
        subproject the failing object belongs to and not just the package.
        """
        fn = self._fn(self.DISPLAY_MANAGER.read_text(),
                      'build_commands_accountsservice')
        flag = '-D c_args=-Wno-implicit-function-declaration'
        assert flag in fn, \
            'mocklibc needs the GCC 14 implicit-declaration error relaxed'
        # The flag has to sit on the meson setup invocation itself: a bare
        # export reaches the top-level compiler but is not recorded as a
        # base option, which is what makes it apply to subprojects too.
        setup = fn[fn.index('meson setup'):]
        assert flag in setup.split('&&', 1)[0], \
            'c_args must be a meson setup option to reach mocklibc'
        for want in ('--prefix=/usr', '--buildtype=release',
                     '-D admin_group=adm', 'ninja install'):
            assert want in fn, f'accountsservice meson lost {want}'

    def test_polkit_installs_its_pam_stack_where_libpam_looks(self):
        """polkit's meson default for pam_prefix is <prefix>/lib/pam.d, a
        directory libpam never reads, so the generated polkit-1 stack
        would be unreachable and every authorisation would fall through
        to the deny-all /etc/pam.d/other.  os_type=lfs is the book's flag
        for a system without /etc/lfs-release, which no stage creates.
        """
        fn = self._fn(self.DISPLAY_MANAGER.read_text(),
                      'build_commands_polkit')
        assert '-D pam_prefix=/etc/pam.d' in fn
        assert '-D os_type=lfs' in fn
        assert 'authfw=shadow' not in fn, \
            'Linux-PAM is installed, so polkit keeps the PAM backend'
        assert '-D man=false' in fn
        # The book's polkitd account: the daemon drops privileges to it
        # and its D-Bus policy references the user by name.
        assert 'groupadd -fg 27 polkitd' in fn
        assert 'useradd -c "PolicyKit Daemon Owner"' in fn

    def test_polkit_removes_the_leftovers_the_sysv_book_removes(self):
        """postlfs/polkit, "Remove some files that aren't useful on a SysV
        system".

        The sysvinit variant redirects systemdsystemunitdir to /tmp and
        then deletes the generated units plus the sysusers.d/tmpfiles.d
        drop-ins, which only systemd ever reads.  The script implemented
        the redirect but never the cleanup, so a sysvinit image shipped
        polkit units stranded in /tmp and two dead directories.  Under
        systemd both must survive: lfs/06a builds it with -Dtmpfiles=true.
        """
        fn = self._fn(self.DISPLAY_MANAGER.read_text(),
                      'build_commands_polkit')
        assert 'unitdir=/tmp' in fn, \
            'the SysV variant must still redirect the unit directory'
        assert 'rm -f /tmp/*.service' in fn
        assert 'rm -rf /usr/lib/sysusers.d /usr/lib/tmpfiles.d' in fn
        if self.POLKIT_BOOK.exists():
            book = self.POLKIT_BOOK.read_text(errors='replace')
            assert 'rm -v /tmp/*.service' in book, \
                'the book dropped the SysV polkit cleanup'
            assert '{sysusers,tmpfiles}.d' in book, \
                'the book no longer removes those two directories'
        # The cleanup is the function's last command and run_build calls it
        # from an "if" condition, where set -e is suspended: without its own
        # status tracking a successful rm would mask a failed ninja, the
        # exact masking that hid the #230 systemd build failure.
        assert 'rc=0' in fn and '|| rc=1' in fn, \
            'polkit must track the build status itself'
        assert fn.rstrip().endswith('return "$rc"'), \
            'polkit must report the build status, not the cleanup status'
        guard = 'if [ "$rc" -eq 0 ]'
        assert guard in fn, 'the cleanup must run only after a good build'
        tail = fn.split(guard)[1]
        assert 'rm -f /tmp/*.service' in tail, \
            'a failed build must not run the cleanup'
        assert '!= systemd' in tail, \
            'a systemd profile keeps its own sysusers.d and tmpfiles.d'


class TestNightly232IsoOutputGuardrails:
    """Nightly #232 published no ISO for any profile, and never an arm64 one.

    Three independent defects, each of which alone was enough to lose the
    artifact:

    * final/14 and final/15 both derived their output directory from
      `dirname "$LFS"`.  builder.py exports LFS as its --output directory,
      so that put the ISO one level above where build(), sign_iso(),
      generate_sbom(), create_writable_media() and every workflow look for
      it.  The minimal job ran final/14 for 28m22s, exited 0, and still
      logged "No ISO for this profile, skipping pointer",
    * both mksquashfs calls packed $LFS whole, and $LFS doubles as the
      build's scratch directory, so the image carried a thousand source
      tarballs - most of that 28m22s - plus, on a --resume-from installer
      run, the previous ISO,
    * the installer stage was gated on architecture == x86_64 because
      final/14 was an x86-only hybrid, which made an ISO asset depend on
      the target rather than on the build and left arm64, pinebook and
      brax3 as rootfs-tarball-only releases with no bootable medium.
    """

    INSTALLER = Path('final/14-create-installer.sh')
    LIVE = Path('final/15-create-live-system.sh')
    INITRAMFS = Path('final/12-create-initramfs.sh')
    ARM64_KERNEL = Path('config/kernel-config-arm64')

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    @staticmethod
    def _mksquashfs(code):
        """Return the mksquashfs statement with its continuation lines."""
        match = re.search(r'mksquashfs "\$LFS"((?:[^\n]*\\\n)*[^\n]*)', code)
        assert match, 'the stage no longer packs $LFS with mksquashfs'
        return match.group(0)

    def _assert_x86_only(self, code, needle):
        """Assert needle only ever runs on a non-aarch64 target."""
        index = code.index(needle)
        branch = code.rindex('if [', 0, index)
        assert '!= "aarch64"' in code[branch:index], \
            f'{needle} must stay inside a non-aarch64 branch: arm64 ' \
            f'firmware is UEFI only and has no BIOS equivalent to load'

    def test_both_iso_stages_write_into_lfs(self):
        """The ISO must land in $LFS, which is builder.py's output_dir.

        Every consumer resolves output_dir/ISO_NAME.  Parenting the image
        off `dirname "$LFS"` built it successfully and then reported it
        missing, which is the worst failure mode available: a 28-minute
        stage that exits 0 and produces nothing anyone can find.
        """
        installer = self._code(self.INSTALLER.read_text())
        live = self._code(self.LIVE.read_text())
        assert 'INSTALLER_ISO="${LFS}/${ISO_NAME:-lfs-installer.iso}"' \
            in installer, 'final/14 must write the ISO into $LFS'
        assert 'ISO_OUT="${LFS}/${ISO_NAME:-lfs-installer.iso}"' in live, \
            'final/15 must write the ISO into $LFS'
        for name, code in (('final/14', installer), ('final/15', live)):
            assert not re.search(r'(INSTALLER_ISO|ISO_OUT)="\$\(dirname',
                                 code), \
                f'{name} must not write the ISO above $LFS'

    def test_iso_scratch_stays_outside_the_packed_tree(self):
        """Nothing mksquashfs feeds on may grow inside the tree it packs.

        A live.squashfs or an iso-root/ under $LFS would be packed into the
        very image it feeds, while changing size under the reader.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert 'SCRATCH_DIR="$(dirname "$LFS")"' in code, \
                f'{script} keeps no scratch directory outside $LFS'
            for var in ('ISO_ROOT', 'EFI_IMG', 'EFI_MOUNT', 'EFI_EXTRACT',
                        'SQUASHFS', 'ISO_DIR', 'VERIFY_EFI'):
                match = re.search(rf'^\s*{var}="([^"]+)"$', code,
                                  re.MULTILINE)
                if match:
                    assert match.group(1).startswith('${SCRATCH_DIR}/'), \
                        f'{script}: {var} must live outside $LFS, ' \
                        f'got {match.group(1)}'

    def test_installer_squashfs_excludes_build_tree_and_prior_iso(self):
        """$LFS is the rootfs *and* the build's scratch directory.

        Excluding "dir/*" rather than "dir" is deliberate and load-bearing:
        busybox switch_root MS_MOVEs /proc, /sys and /run into the new root
        and fails outright when those mount points are absent, so the
        directories have to survive empty.  /dev is the exception: the
        overlay live root unmounts the initramfs devtmpfs before
        switch_root, so the packed rootfs must carry the static nodes
        (console, null, ...) itself or the boot goes silent the instant
        init takes over (0.57.4 sysvinit ISOs).  /sys is the second
        exception, for the same reason: it has to keep sys/fs/cgroup.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            call = self._mksquashfs(code)
            assert '-wildcards' in call, \
                f'{script}: exclude patterns are ignored without -wildcards'
            for excluded in ('"sources/*"', '"logs/*"', '"cache/*"',
                             '"backups/*"', '"live/*"', '"tools/*"',
                             '"packages/*"', '"lpm-repo/*"', '"sysroot/*"',
                             '"*.iso"', '"*.iso.sig"'):
                assert excluded in call, \
                    f'{script} packs the build tree: {excluded} is missing'
            tokens = re.findall(r'"([^"]+)"', call.split('-e ', 1)[1])
            # /sys is no longer emptied: a wildcard matching a directory
            # prunes its whole subtree, and "sys/*" is what shipped an image
            # with no /sys/fs/cgroup -- mkdir on a mounted sysfs returns EPERM,
            # so S00mountvirtfs aborted (lg3d nightly 20261106).
            for mountpoint in ('proc', 'run'):
                assert f'{mountpoint}/*' in tokens, \
                    f'{script} must empty {mountpoint}/ without removing it'
                assert mountpoint not in tokens, \
                    f'{script} removes the {mountpoint} mount point that ' \
                    f'switch_root has to move into the new root'
            for mountpoint in ('sys',):
                assert f'{mountpoint}/*' not in tokens, \
                    f'{script} excludes {mountpoint}/* and ships no '\
                    f'/sys/fs/cgroup mountpoint'
                assert mountpoint not in tokens, \
                    f'{script} removes the /{mountpoint} directory that '\
                    f'switch_root has to move into the new root'
            # /dev is packed with the static nodes the stage mknod's, not
            # excluded: excluding dev/* is exactly what left the 0.57.4
            # images with an empty /dev and a silent console.
            assert 'dev/*' not in tokens, \
                f'{script} excludes dev/* and ships an empty /dev again'
            assert 'dev' not in tokens, \
                f'{script} removes the /dev directory the static nodes ' \
                f'are created in'

    def test_arm64_installer_is_uefi_only(self):
        """The aarch64 image must carry no x86 boot structure at all.

        isolinux has no arm64 port, an isohybrid MBR/GPT is x86 firmware
        data, `insmod vbe` drives x86 BIOS video services and makes GRUB
        stop reading the config file - taking the menu entries with it -
        and chainloader is not built for arm64-efi.
        """
        code = self._code(self.INSTALLER.read_text())
        arm = code[code.index('aarch64)'):code.index('x86_64)')]
        assert 'GRUB_EFI_TARGET="arm64-efi"' in arm
        assert 'EFI_BINARY_NAME="BOOTAA64.EFI"' in arm, \
            'arm64 firmware looks for BOOTAA64.EFI on removable media'
        # builder.py no longer gates the stage on x86_64, so the stage has
        # to refuse an architecture it cannot build an image for itself.
        assert 'Unsupported architecture' in code, \
            'final/14 must reject an architecture it has no image type for'
        for guarded in ('mkdir -p "$ISO_ROOT/isolinux"',
                        'echo "    insmod vbe"',
                        'chainloader +1'):
            self._assert_x86_only(code, guarded)
        # isolinux.bin and isohdpfx.bin are copied from the else arm of the
        # EFI-image conditional rather than under an arch test of their own,
        # so locate that arm instead of searching backwards for an `if [`.
        efi = code[code.index('[INFO] Creating arm64 UEFI boot image'):]
        split = efi.index('\nelse\n')
        arm_arm, x86_arm = efi[:split], efi[split:]
        x86_arm = x86_arm[:x86_arm.index('\nfi\n')]
        for needle in ('isolinux_payload "$ISO_ROOT/isolinux"',
                       'ISOHDPFX=$(isolinux_file isohdpfx.bin)'):
            assert needle in x86_arm, \
                f'{needle} must sit in the non-aarch64 arm of the EFI ' \
                f'conditional: isolinux is an x86 BIOS loader with no ' \
                f'arm64 port'
            assert needle not in arm_arm, \
                f'{needle} leaked into the aarch64 arm'
        # grub-mkstandalone embeds grub.cfg in a memdisk inside the EFI
        # image, so booting does not depend on GRUB's iso9660 driver
        # finding it on the media - and needing no loop mount, no mkfs.vfat
        # and no root is what lets the stage run as the unprivileged
        # builder user.
        standalone = arm_arm
        assert 'grub-mkstandalone -O "$GRUB_EFI_TARGET"' in standalone
        assert 'mount' not in standalone and 'mkfs.vfat' not in standalone, \
            'the arm64 path must need no privileged loop mount'
        assert 'boot/grub/grub.cfg=$GRUB_CFG' in standalone, \
            'grub.cfg has to be packed into the memdisk'
        xorriso = code[code.index('UEFI-only ISO with xorriso'):]
        xorriso = xorriso[:xorriso.index('\nelse')]
        assert '-e "EFI/BOOT/$EFI_BINARY_NAME"' in xorriso, \
            'the EFI image must be the *primary* El Torito boot entry'
        assert '-no-emul-boot' in xorriso
        for x86_only in ('-eltorito-alt-boot', '-isohybrid-mbr',
                         '-isohybrid-gpt-basdat',
                         '-b isolinux/isolinux.bin'):
            assert x86_only not in xorriso, \
                f'{x86_only} writes an x86 boot structure arm64 ignores'

    def test_installer_verifies_its_own_eltorito_entry(self):
        """xorriso accepts an -e path that is absent from the tree.

        It then writes an ISO with no usable El Torito record at all and
        still exits 0, so the loader has to be read back out of the
        finished image.  Every GRUB EFI image is PE/COFF and starts "MZ".
        """
        code = self._code(self.INSTALLER.read_text())
        tail = code[code.index('-osirrox on'):]
        assert '/EFI/BOOT/$EFI_BINARY_NAME' in tail
        assert '"MZ"' in tail, \
            'the PE/COFF magic has to be checked, not just the extract'
        failure = tail[tail.index('carries no bootable'):]
        assert '"$INSTALLER_ISO"' in failure and 'rm -f' in failure, \
            'a rejected ISO must be deleted, or a later stage publishes it'
        assert 'exit 1' in failure

    def test_live_stage_refuses_aarch64(self):
        """final/15 must say so up front instead of writing a dead image.

        builder.py now skips the stage on aarch64, but the stages also run
        by hand and from build-iso-from-cache.yml, where nothing gates
        them.  An x86 boot sector wrapping an arm64 rootfs is silently
        unbootable and nobody would notice until it shipped.
        """
        code = self._code(self.LIVE.read_text())
        guard = code[code.index('if [ "$ARCH" = "aarch64" ]; then'):]
        guard = guard[:guard.index('\nfi')]
        assert 'x86_64-only' in guard
        assert 'final/14' in guard, \
            'the message must say where an arm64 target gets its medium'
        assert 'exit 1' in guard

    def test_initramfs_rejects_a_dynamic_or_foreign_busybox(self):
        """The initramfs has no libc yet, so busybox must be static.

        A dynamic one is copied happily and then dies at exec with "No such
        file or directory", which reads like a missing file rather than a
        missing interpreter.  busybox is built from source INSIDE the $LFS
        chroot so it links the target's baseline glibc (see
        TestNightlyLg3d125BusyboxChrootAvx); the built binary is verified
        static with readelf before it is installed into the initramfs.
        """
        code = self._code(self.INITRAMFS.read_text())
        fn = code[code.index('is_static_binary() {'):]
        fn = fn[:fn.index('\n}\n')]
        assert 'readelf -lW' in fn and 'INTERP' in fn, \
            'PT_INTERP is the authoritative static/dynamic discriminator'
        assert 'BUSYBOX_VERSION=' in code, \
            'busybox version must be pinned for reproducible builds'
        assert 'make defconfig' in code, \
            'busybox must be configured with defconfig'
        assert 'CONFIG_STATIC=y' in code, \
            'busybox must be built as a static binary'
        assert 'is_static_binary "$BUSYBOX_BUILT_BIN"' in code, \
            'the built busybox must be verified as static before installation'

    def test_arm64_kernel_can_mount_its_own_iso(self):
        """The arm64 ISO rootfs is an xz squashfs on ISO9660 behind a loop.

        CONFIG_SQUASHFS_XZ is a separate symbol defaulting to n, so
        CONFIG_SQUASHFS alone mounts nothing - the kernel would see the
        media, fail the mount and drop to a shell.
        """
        code = self._code(self.ARM64_KERNEL.read_text())
        for symbol in ('CONFIG_BLK_DEV_INITRD=y', 'CONFIG_DEVTMPFS=y',
                       'CONFIG_ISO9660_FS=y', 'CONFIG_SQUASHFS=y',
                       'CONFIG_SQUASHFS_XZ=y', 'CONFIG_BLK_DEV_LOOP=y'):
            assert symbol in code, \
                f'kernel-config-arm64 lacks {symbol}, so the ISO cannot ' \
                f'mount its own rootfs'
        # CONFIG_CMDLINE_FORCE overrides whatever the bootloader passes,
        # which is exactly why the initramfs has to probe /dev/sr0 itself.
        # If the FORCE is ever dropped, that coupling needs re-examining
        # rather than being silently relied upon.
        assert 'CONFIG_CMDLINE_FORCE=y' in code


class TestIsolinuxBiosPayloadGuardrails:
    """The nightly ISOs booted to "Failed to load ldlinux.c32".

    syslinux 6.x splits its loader in two: isolinux.bin is a ~38 KiB first
    stage whose only job is to load ldlinux.c32 - the core - from the same
    directory on the boot media, and ldlinux.c32 in turn loads
    libcom32.c32.  final/14 copied isolinux.bin alone and final/15 copied
    the modules only when the Debian directory happened to exist, so every
    image shipped a bootloader that could not boot.

    Nothing in the pipeline could have caught it, which is why these
    guardrails exist as well as the fix: xorriso exits 0 on an incomplete
    payload, and tools/qemu-boot-smoke.sh boots with -kernel/-initrd, so it
    never executes isolinux at all.  Only reading the modules back out of
    the finished image turns this failure class into a build error.
    """

    INSTALLER = Path('final/14-create-installer.sh')
    LIVE = Path('final/15-create-live-system.sh')
    INITRAMFS = Path('final/12-create-initramfs.sh')
    HOST = Path('host/02-prepare-host.sh')
    LG3D_WF = Path('.github/workflows/looking-glass.yml')

    # The payload isolinux needs beside it.  menu.c32/vesamenu.c32 are not
    # among them because neither cfg uses `ui`, and libutil.c32 is included
    # as part of the module set ldlinux expects to find on the media.
    MODULES = ('ldlinux.c32', 'libcom32.c32', 'libutil.c32')

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    @staticmethod
    def _fn(content, name):
        body = content.split(f'{name}() {{', 1)[1]
        return body.split('\n}\n', 1)[0]

    def test_payload_is_probed_across_distro_layouts(self):
        """A single hard-coded prefix is what made the failure silent.

        Debian/Ubuntu keep isolinux.bin in /usr/lib/ISOLINUX and the
        modules in /usr/lib/syslinux/modules/bios, Fedora and openSUSE put
        both in /usr/share/syslinux, Arch in /usr/lib/syslinux/bios.  A
        stage that only knows one of them ships an unbootable ISO wherever
        the other is used - including every local build on a non-Debian
        host.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            start = code.index('ISOLINUX_DIRS=(')
            dirs = code[start:code.index(')\n', start)]
            for prefix in ('/usr/lib/ISOLINUX',
                           '/usr/lib/syslinux/modules/bios',
                           '/usr/lib/syslinux/bios',
                           '/usr/share/syslinux'):
                assert prefix in dirs, \
                    f'{script} does not probe {prefix}'

    def test_modules_are_a_hard_requirement_not_an_optional_glob(self):
        """The old step was `cp modules/*.c32 ... || true` behind an -d test.

        A glob that matches nothing and an error swallowed by `|| true`
        cannot fail a build, so the defect could only ever surface on the
        boot media.  Every file must be resolved and a missing one must
        abort the stage with the package name to install.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            payload = self._fn(code, 'isolinux_payload')
            for module in ('isolinux.bin',) + self.MODULES:
                assert module in payload, \
                    f'{script} no longer packs {module}'
            assert 'return 1' in payload, \
                f'{script} must fail, not warn, on a missing module'
            assert '|| true' not in payload and '*.c32' not in payload, \
                f'{script} hides a missing module again'
            assert 'syslinux-common' in payload, \
                f'{script} must name the package that fixes it'
            # The call site has to propagate that failure.
            assert 'isolinux_payload "$ISO' in code
            assert '|| exit 1' in code, \
                f'{script} continues after an incomplete payload'

    def test_iso_stages_read_the_payload_back_out_of_the_image(self):
        """The finished image is the only place the defect is visible.

        xorriso writes an ISO and exits 0 whatever the payload contains, so
        both stages must extract the modules again and reject the image -
        deleting it, or a later stage publishes the file it just proved
        unbootable.
        """
        for script, var in ((self.INSTALLER, '$INSTALLER_ISO'),
                            (self.LIVE, '$ISO_OUT')):
            code = self._code(script.read_text())
            start = code.index(
                'for need in isolinux.bin ldlinux.c32 libcom32.c32')
            # final/14 keeps its loop inside the non-aarch64 conditional,
            # so the terminating `done` is indented there and not here.
            loop = re.split(r'\n\s*done\n', code[start:], maxsplit=1)[0]
            for module in ('isolinux.bin', 'ldlinux.c32', 'libcom32.c32'):
                assert module in loop, \
                    f'{script} does not verify {module} in the image'
            assert '-osirrox on -indev "' + var + '"' in loop, \
                f'{script} must read the payload out of the finished image'
            assert '"/isolinux/$need"' in loop, \
                f'{script} must extract from the image, not the scratch tree'
            failure = loop[loop.index('carries no /isolinux/'):]
            assert f'"{var}"' in failure and 'rm -f' in failure, \
                f'{script} must delete an ISO it rejected'
            assert 'exit 1' in failure

    def test_initramfs_can_mount_the_boot_media(self):
        """An ISO that boots isolinux still needs its root mounted.

        Both ISOs pass root=/dev/sr0, and the static busybox in the
        initramfs has no /etc/filesystems to consult, so a bare mount of an
        optical device falls through to the fstype list.  With only disk
        filesystems there, isolinux loads and the kernel then drops to a
        shell at "Failed to mount /dev/sr0".
        """
        code = self._code(self.INITRAMFS.read_text())
        try_mount = self._fn(code, 'try_mount')
        for fstype in ('iso9660', 'udf'):
            assert fstype in try_mount, \
                f'try_mount cannot mount the live media as {fstype}'

    def test_build_hosts_install_the_modules(self):
        """isolinux does not depend on syslinux-common on Debian/Ubuntu.

        The CI apt lists and host/02 install `isolinux` with
        --no-install-recommends, which leaves the modules off the host and
        would now abort every ISO stage; the package has to be named.
        """
        host = self._code(self.HOST.read_text()) \
            if self.HOST.exists() else ''
        assert 'syslinux-common' in host, \
            'host/02 must install the Debian/Ubuntu module package'
        wf = self.LG3D_WF.read_text()
        assert 'syslinux-common' in wf, \
            'looking-glass.yml must install the module package the ISO stage needs'


class TestLiveIsoUefiHybridGuardrails:
    r"""The shipped lg3d live ISO was BIOS-only for 8 months.

    final/15 only ever *consumed* a prebuilt
    $LFS/boot/efi/EFI/BOOT/BOOTX64.EFI that nothing in CI created, warned,
    and wrote a BIOS-only image over final/14's hybrid one at the same
    path.  The lg3d "UEFI smoke test" booted QEMU with -kernel/-initrd,
    which bypasses firmware boot-device selection, so it grepped "Linux
    version" and passed even for an ISO with no El Torito EFI entry at
    all.  These guardrails pin the proven hybrid recipe so neither the
    stage nor the smoke test can silently regress to BIOS-only again.

    The recipe was validated end-to-end under OVMF with no -kernel: the
    firmware loads the El Torito no-emulation image as a block device and
    runs \EFI\BOOT\BOOTX64.EFI from a FAT16 on it.  FAT32 (mkfs.vfat
    -F 32 on a small image) and a raw PE binary both fail with "UEFI QEMU
    DVD-ROM ... Not Found".
    """

    LIVE = Path('final/15-create-live-system.sh')
    LG3D_WF = Path('.github/workflows/looking-glass.yml')

    # The x86_64 live fragments whose kernel GRUB's EFI `linux` loader boots.
    # arm64 uses different EFI symbols and already carries CONFIG_EFI_STUB;
    # CONFIG_EFI_MIXED is x86_64-only, so it is not asserted for arm64.
    X86_64_LIVE_KERNEL_CONFIGS = (
        Path('config/kernel-config'),
        Path('config/kernel-config-audio-studio'),
        Path('config/kernel-config-gnu-free'),
    )

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    def _uefi_smoke_step(self):
        """The lg3d UEFI smoke-test step body, comments stripped."""
        wf = self.LG3D_WF.read_text()
        marker = 'Boot artifact in QEMU (smoke test - UEFI mode)'
        assert marker in wf, 'looking-glass.yml lost its UEFI smoke-test step'
        step = wf.split(marker, 1)[1].split('\n      - name:', 1)[0]
        return self._code(step)

    def test_live_iso_builds_its_own_grub_efi_binary(self):
        """final/15 must generate BOOTX64.EFI, not consume a phantom one."""
        code = self._code(self.LIVE.read_text())
        assert 'grub-mkstandalone' in code and 'grub2-mkstandalone' in code, \
            'final/15 must resolve grub-mkstandalone (Fedora: grub2-)'
        assert '-O x86_64-efi' in code, \
            'final/15 must build the EFI binary for x86_64-efi'
        assert '/usr/lib/grub/x86_64-efi/modinfo.sh' in code, \
            'final/15 must require the x86_64-efi modules it packs from'
        # The old consume-a-prebuilt-EFI path is what made it BIOS-only.
        assert 'boot/efi/EFI/BOOT' not in code, \
            'final/15 must not consume a prebuilt EFI file nobody creates'
        # The historical defect was a SILENT downgrade: EFI was consumed from a
        # phantom prebuilt file, so every image came out BIOS-only with nobody
        # asking.  BIOS is now an explicit, param-driven mode selected by
        # live_system.boot_mode (default hybrid), so the invariant to protect
        # is that no downgrade can happen silently -- not that the word 'bios'
        # never appears.  EFI_OPTION was the flag that made the fallback both
        # opt-in and silent; it must not come back.
        assert 'EFI_OPTION' not in code, \
            'final/15 must not keep the silent EFI-vs-BIOS fallback'
        assert 'LFS_CONFIG_LIVE_SYSTEM_BOOT_MODE:-hybrid' in code, \
            'final/15 must default the live boot mode to hybrid'
        assert 'case "$BOOT_MODE"' in code, \
            'final/15 must build the image from an explicit boot mode'

    def test_live_iso_bios_mode_is_gated_never_the_default(self):
        """BIOS is a mode you ask for; hybrid is what you get by default.

        lg3d ships BIOS-only by passing --boot bios; every other profile keeps
        the hybrid media.  final/15 must therefore gate the EFI construction
        behind an explicit boot mode whose default is hybrid, so a leg that
        forgot --boot still produces the hybrid image rather than silently
        dropping the EFI entry -- the exact silent regression this class exists
        to forbid.
        """
        code = self._code(self.LIVE.read_text())
        assert 'BOOT_MODE="${LFS_CONFIG_LIVE_SYSTEM_BOOT_MODE:-hybrid}"' in code, \
            'final/15 must read the boot mode and default it to hybrid'
        # The EFI branch is skipped only when BIOS was explicitly requested.
        assert 'if [ "$BOOT_MODE" != "bios" ]; then' in code, \
            'final/15 must build the EFI image unless bios was selected'
        # And the three constructions are chosen by the mode, not hardcoded.
        for arm in ('bios)', 'uefi)', 'hybrid)'):
            assert arm in code, f'final/15 xorriso construction lacks the {arm} arm'

    def test_live_iso_efi_boot_image_is_fat16_never_fat32(self):
        """FAT32 on a small image is the exact trap OVMF rejects."""
        code = self._code(self.LIVE.read_text())
        assert 'mkfs.vfat -F 16' in code, \
            'final/15 must pin the ESP image to FAT16'
        assert '-F 32' not in code, \
            'final/15 must never build a FAT32 ESP OVMF cannot boot'
        for tool in ('mkfs.vfat', 'mmd', 'mcopy'):
            assert tool in code, \
                f'final/15 must build the FAT with mtools ({tool})'

    def test_live_iso_adds_the_eltorito_efi_entry_and_gpt(self):
        """The hybrid xorriso command must carry the EFI alt-boot entry."""
        code = self._code(self.LIVE.read_text())
        assert '-eltorito-alt-boot -e efi.img -no-emul-boot' in code, \
            'final/15 must add the El Torito EFI boot entry'
        assert '-isohybrid-gpt-basdat' in code, \
            'final/15 must expose the ESP as a GPT partition for sticks'
        assert '-isohybrid-mbr' in code, \
            'final/15 must keep the isohybrid MBR for BIOS'

    def test_live_iso_reads_the_efi_payload_back_out(self):
        """The finished image is the only place the EFI entry is visible."""
        code = self._code(self.LIVE.read_text())
        assert '-extract "/efi.img"' in code, \
            'final/15 must extract /efi.img back out of the finished ISO'
        gate = code[code.index('VERIFY_ESP='):]
        assert '::EFI/BOOT/BOOTX64.EFI' in gate, \
            'final/15 must pull BOOTX64.EFI out of the ESP'
        assert '!= "MZ"' in gate, \
            'final/15 must reject an EFI payload that is not a PE/MZ image'
        assert 'rm -f' in gate and 'exit 1' in gate, \
            'final/15 must delete an ISO whose EFI payload it rejected'

    def test_lg3d_uefi_smoke_test_boots_firmware_not_kernel(self):
        """-kernel bypasses firmware, so it can never prove a UEFI boot."""
        step = self._uefi_smoke_step()
        assert '-cdrom' in step, \
            'the UEFI smoke test must boot the ISO as media'
        assert 'if=pflash' in step, \
            'the UEFI smoke test must run real OVMF firmware'
        assert '-kernel' not in step and '-initrd' not in step, \
            'the UEFI smoke test must NOT bypass firmware with -kernel'
        assert 'GRUB' in step, \
            'the UEFI smoke test must require evidence GRUB EFI ran'

    def test_lg3d_workflow_installs_the_uefi_toolchain(self):
        """The runner needs OVMF + mtools/dosfstools to build and boot."""
        wf = self.LG3D_WF.read_text()
        for dep in ('ovmf', 'mtools', 'dosfstools', 'grub-efi-amd64-bin'):
            assert dep in wf, \
                f'looking-glass.yml must install {dep} for the UEFI path'

    def test_grub_cfg_sets_root_to_the_iso_volume(self):
        """GRUB's default root is the ESP it loaded from, not the ISO9660.

        The standalone BOOTX64.EFI is booted out of the FAT16 efi.img, whose
        only file is \\EFI\\BOOT\\BOOTX64.EFI, so a bare `linux
        /isolinux/vmlinuz` resolves against that ESP and aborts with "file
        `/isolinux/vmlinuz' not found" then "you need to load the kernel
        first" -- the exact failure the shipped 0.57.4 lg3d ISO showed under
        OVMF.  The generated grub.cfg must `search` for the kernel on the
        ISO9660 volume and set root there before the menuentries.  Verified
        under OVMF: without the search line the real ISO cannot boot; with it
        GRUB finds and loads the kernel.
        """
        code = self._code(self.LIVE.read_text())
        assert 'search --file --no-floppy --set=root /isolinux/vmlinuz' in code, \
            'final/15 grub.cfg must search for the kernel on the ISO volume ' \
            'and set root, else GRUB looks in the ESP and finds no vmlinuz'

    def test_x86_64_live_kernels_enable_efi_stub(self):
        """GRUB's EFI `linux` loader needs the kernel's EFI boot stub.

        Without CONFIG_EFI_STUB the bzImage carries no "MZ"/PE header at
        offset 0 (it starts with 0xffff), so GRUB aborts with "kernel DOS
        magic is invalid" and the UEFI menu entry cannot boot -- the ISO then
        only boots in legacy BIOS mode.  CONFIG_EFI depends on ACPI and
        CONFIG_EFI_MIXED depends on EFI_STUB, and lfs/08's `make olddefconfig`
        drops any symbol whose dependency is not itself named, so the whole
        chain must be present in every x86_64 live fragment.
        """
        for cfg in self.X86_64_LIVE_KERNEL_CONFIGS:
            text = cfg.read_text()
            for symbol in ('CONFIG_ACPI=y', 'CONFIG_EFI=y',
                           'CONFIG_EFI_STUB=y', 'CONFIG_EFI_MIXED=y'):
                assert symbol in text, \
                    f'{cfg} lacks {symbol}; GRUB cannot EFI-boot a kernel ' \
                    f'without the EFI stub (kernel DOS magic is invalid)'

    def test_lg3d_uefi_smoke_test_requires_kernel_not_just_grub(self):
        """A GRUB banner alone is not a successful UEFI boot.

        The broken 0.57.4 ISOs printed the GRUB menu and "LFS Live" and then
        died with "file `/isolinux/vmlinuz' not found" or "kernel DOS magic
        is invalid", yet a gate that accepted GRUB/LFS Live passed.  The
        smoke test must fail on those GRUB fatal errors and require evidence
        the chain-loaded kernel actually started.

        Nightly 20261106 showed the other half of the problem: the positive
        marker was "Linux version", read off the serial log, while the
        shipped kernel cmdline named no serial console at all -- the kernel
        writes its log to the console the loader chose, VGA here, so that log
        only ever held GRUB's own text and the step could not see the kernel
        whether it booted or died.  The gate now requires a marker the
        initramfs writes to /dev/console, which final/15 routes to the serial
        line, and rejects a sysinit that aborts after switch_root.
        """
        step = self._uefi_smoke_step()
        assert 'DOS magic is invalid' in step, \
            'the UEFI smoke test must fail on a kernel with no EFI stub'
        assert 'you need to load the kernel first' in step, \
            'the UEFI smoke test must fail when GRUB could not load the kernel'
        assert 'Live media detected' in step, \
            'the UEFI smoke test must require the initramfs to reach its root '\
            'logic, on a console the kernel actually writes to'
        assert 'Press Enter to continue' in step, \
            'the UEFI smoke test must reject a rootfs init that aborts its boot'


class TestCalamaresBuildStageGuardrails:
    """Guardrails for the opt-in 'calamares-build' stage (blfs/29).

    blfs/22 has only ever written Calamares configuration: nothing in the
    built system compiled the installer, so the live media shipped an
    "Install" boot entry pointing at a binary that did not exist.  blfs/29
    compiles the chain - popt, gptfdisk, dosfstools, parted, Qt6, ECM, the
    KF6 trio, polkit-qt-1, yaml-cpp, kpmcore and Calamares - and is
    strictly opt-in through installer.type, because it adds hours of
    compilation to legs that already run near GitHub's six-hour cap.

    The post-condition matters more than the package list: Calamares'
    KPMcoreHelper.cmake skips the partition module with a single cmake
    status line when it cannot find a suitable kpmcore, so a build that
    "succeeded" without libcalamares_viewmodule_partition.so reproduces
    exactly the silent hole this stage exists to close.
    """

    SCRIPT = Path('blfs/29-build-calamares.sh')
    SOURCES = Path('packages/custom-sources.list')

    BOOKS = {
        'popt': Path('docs/books/general/popt.html'),
        'dosfstools': Path('docs/books/postlfs/dosfstools.html'),
        'gptfdisk': Path('docs/books/postlfs/gptfdisk.html'),
        'parted': Path('docs/books/postlfs/parted.html'),
        'polkit-qt-1': Path('docs/books/kde/polkit-qt.html'),
        'qt6': Path('docs/books/x/qt6.html'),
    }

    # The order the stage builds in.  Each entry is a hard prerequisite of
    # the ones after it: gptfdisk's sgdisk links popt, the KF6 trio and
    # kpmcore need Qt6 plus ECM, kpmcore needs PolkitQt6-1, and Calamares
    # needs all of that plus yaml-cpp.
    ORDER = ('popt', 'gptfdisk', 'dosfstools', 'parted', 'qt6',
             'extra-cmake-modules', 'kcoreaddons', 'ki18n',
             'kwidgetsaddons', 'polkit-qt-1', 'yaml-cpp', 'kpmcore',
             'calamares')

    # Pins the stage cannot build without.  None of yaml-cpp, kpmcore or
    # calamares has a BLFS book page and the official wget-list carries
    # only the KF6 frameworks that have one of their own, so all six live
    # in the override file.
    PINS = (
        'https://download.kde.org/stable/frameworks/6.17/'
        'kcoreaddons-6.17.0.tar.xz',
        'https://download.kde.org/stable/frameworks/6.17/ki18n-6.17.0.tar.xz',
        'https://download.kde.org/stable/frameworks/6.17/'
        'kwidgetsaddons-6.17.0.tar.xz',
        'https://github.com/jbeder/yaml-cpp/archive/refs/tags/'
        'yaml-cpp-0.7.0.tar.gz',
        'https://download.kde.org/stable/release-service/25.08.0/src/'
        'kpmcore-25.08.0.tar.xz',
        'https://github.com/calamares/calamares/releases/download/'
        'v3.3.14/calamares-3.3.14.tar.gz',
    )

    @pytest.fixture(scope='class')
    def content(self):
        return self.SCRIPT.read_text()

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    @staticmethod
    def _fn(content, name):
        body = content.split(f'{name}() {{', 1)[1]
        return body.split('\n}\n', 1)[0]

    @classmethod
    def _inner(cls, content):
        match = re.search(
            r"cat <<'INNEREOF' \| run_privileged tee.*?\n(.*?)^INNEREOF$",
            content, re.DOTALL | re.MULTILINE)
        assert match, 'blfs/29 has no INNEREOF chroot payload'
        return match.group(1)

    @classmethod
    def _book(cls, name):
        """Text of every <pre class="userinput"> block of a vendored page.

        The book pages are optional in a checkout, so callers skip when the
        page is absent; when it is present the stage must agree with it.
        """
        from html import unescape
        page = cls.BOOKS[name]
        if not page.exists():
            return None
        html = page.read_text(errors='replace')
        blocks = re.findall(r'<pre class="userinput">(.*?)</pre>',
                            html, re.DOTALL)
        return unescape(re.sub(r'<[^>]+>', '', ' '.join(blocks)))

    def test_script_exists_is_strict_and_executable(self, content):
        assert self.SCRIPT.exists(), '29-build-calamares.sh must exist'
        assert 'set -euo pipefail' in content
        assert os.access(self.SCRIPT, os.X_OK), \
            'the stage must be executable like every other stage script'

    def test_stage_is_opt_in_on_the_installer_type(self, content):
        """The guard reads installer.type, not the profile flag.

        Gating on LFS_PROFILE_GRAPHICAL_INSTALLER as well would make
        --installer calamares a no-op on every profile that declares the
        flag off, i.e. on all of them until the plumbing PR flips one.
        """
        code = self._code(content)
        assert 'INSTALLER_TYPE="${LFS_CONFIG_INSTALLER_TYPE:-none}"' in code
        assert 'if [ "$INSTALLER_TYPE" != "calamares" ]; then' in code
        assert 'calamares-build stage skipped' in code
        guard = code[code.index('INSTALLER_TYPE='):code.index('IN_DOCKER=')]
        assert 'LFS_PROFILE_GRAPHICAL_INSTALLER' not in guard, \
            'the CLI override must be able to enable the stage on its own'
        assert 'exit 0' in guard, 'a disabled stage must exit cleanly'

    def test_disabled_stage_exits_zero(self, tmp_path):
        env = dict(os.environ)
        env['LFS'] = str(tmp_path)
        env.pop('LFS_CONFIG_INSTALLER_TYPE', None)
        result = subprocess.run(['bash', str(self.SCRIPT)],
                                capture_output=True, text=True, env=env)
        assert result.returncode == 0, result.stderr
        assert 'calamares-build stage skipped' in result.stdout

    def test_docker_mode_skips_before_touching_the_chroot(self, content):
        code = self._code(content)
        assert 'Docker mode - skipping the Calamares build chain' in code
        docker = code.index('Docker mode - skipping the Calamares build chain')
        assert docker < code.index('[ -x "$LFS/bin/bash" ]'), \
            'the container has no LFS tree to chroot into'
        assert 'exit 0' in code[docker:docker + 200]

    def test_chroot_runs_with_a_clean_env(self, content):
        assert 'chroot "$LFS" /usr/bin/env -i' in content

    def test_every_package_is_required(self, content):
        """Each package is a link in the chain the partition page needs.

        An 'optional' classification here would let a failed kpmcore or
        yaml-cpp produce a Calamares with no partition module - a green
        stage and a decorative installer.
        """
        code = self._code(self._inner(content))
        assert 'run_build optional' not in code
        called = re.findall(r'run_build\s+(\w+)\s+(\S+)', code)
        assert called, 'the stage schedules nothing'
        assert all(mode == 'required' for mode, _ in called)
        assert tuple(pkg for _, pkg in called) == self.ORDER
        assert 'aborting stage' in code
        assert 'declare -F "$fn"' in code

    def test_dependency_order(self, content):
        """popt before gptfdisk, Qt6/ECM before the KF6 trio, kpmcore
        before Calamares."""
        code = self._code(self._inner(content))
        positions = [code.index(f'run_build required {pkg}')
                     for pkg in self.ORDER]
        assert positions == sorted(positions), \
            'the build order no longer matches the dependency chain'
        assert positions[0] == min(positions), \
            'popt must be first: sgdisk cannot link without it'

    def test_partition_module_is_a_hard_postcondition(self, content):
        """The plugin is asserted inside the chroot and again from the host.

        The host-side check is the one that survives a --resume-from run
        which skipped the build: an in-chroot marker file cannot prove
        anything about the tree the release pipeline ships.
        """
        plugin = 'libcalamares_viewmodule_partition.so'
        inner_code = self._code(self._inner(content))
        assert plugin in inner_code
        assert inner_code.index('run_build required calamares') < \
            inner_code.index('verify_partition_module\n'), \
            'the post-condition must run after Calamares is installed'
        assert 'refusing to continue' in inner_code
        assert 'return 1' in self._fn(inner_code, 'verify_partition_module')

        outer_code = self._code(content).split('INNEREOF')[2]
        assert plugin in outer_code, \
            'the host side must re-assert the partition plugin'
        assert '[ ! -x "$LFS/usr/bin/calamares" ]' in outer_code
        # Both checks must fail the stage, not warn about it.
        tail = outer_code[outer_code.index(plugin):]
        assert 'exit 1' in tail
        assert 'log_warning' not in tail

    def test_is_installed_covers_every_package(self, content):
        """Idempotency: a re-run must recognise all thirteen packages."""
        cases = self._fn(self._inner(content), 'is_installed')
        for pkg in self.ORDER:
            assert f'{pkg})' in cases, \
                f'is_installed has no {pkg} case, so a re-run rebuilds it'
        assert '/var/lib/lfs-builder/calamares' in self._inner(content), \
            'the stage must keep its idempotency markers'

    def test_qt6_is_trimmed_and_cannot_degrade_to_a_full_build(self, content):
        """The keep list is a documented deviation; the skip list is derived.

        Building all of qt-everywhere-src is what pushes the kde and full
        legs past GitHub's six-hour cap, so a keep list that stopped
        matching anything must fail instead of silently falling back to a
        full build.
        """
        code = self._code(content)
        assert 'QT_KEEP_MODULES="qtbase qtsvg qttools qttranslations"' in code
        body = self._fn(self._inner(content), 'build_qt6')
        assert 'skip+=(-skip "$module")' in body
        assert 'refusing to build all of qt-everywhere-src' in body
        # rc tracking: run_build calls build_qt6 from an "if" condition,
        # where set -e is suspended (nightly #232).
        assert 'rc=0' in body and '|| rc=1' in body, \
            'a failed ninja must not reach the marker file'
        assert body.rstrip().endswith('log_success "qt6 installed"')

    def test_qt6_keeps_every_flag_the_book_passes(self, content):
        book = self._book('qt6')
        if book is None:
            pytest.skip('docs/books/x/qt6.html is not vendored')
        body = self._fn(self._inner(content), 'build_qt6')
        for flag in ('-sysconfdir /etc/xdg', '-dbus-linked',
                     '-openssl-linked', '-system-sqlite',
                     '-nomake examples', '-no-rpath', '-no-sbom',
                     '-syslog'):
            assert flag in book, f'the book dropped {flag}'
            assert flag in body, f'qt6 configure lost {flag}'
        # The two documented deviations: /usr instead of the book's
        # /opt/qt6 (same choice blfs/09c makes) and a derived skip list
        # instead of the book's three hardcoded -skip modules.
        assert '-prefix /usr' in body
        assert '-prefix $QT6PREFIX' not in body
        assert 'ninja install' in body
        # No profile targets i686, so the book's 32-bit qtypes.h sed is
        # deliberately not reproduced.
        assert 'qtypes.h' not in self._code(content)

    def test_yaml_cpp_raises_the_cmake_policy_floor(self, content):
        """yaml-cpp declares cmake_minimum_required(VERSION 3.4) and the
        book's cmake is 4.1, which refuses to configure anything older
        than 3.5 without the floor (same reason 08a and 09c pass it).
        """
        body = self._fn(self._inner(content), 'build_commands_yaml_cpp')
        assert '-D CMAKE_POLICY_VERSION_MINIMUM=3.5' in body
        assert '-D YAML_BUILD_SHARED_LIBS=ON' in body, \
            'Calamares\' FindYAMLCPP looks for a libyaml-cpp to link'
        assert '-D YAML_CPP_BUILD_TESTS=OFF' in body, \
            'the tests pull a bundled googletest the offline chroot lacks'

    def test_yaml_cpp_patches_the_missing_cstdint_include(self, content):
        """nightly lg3d #57: yaml-cpp 0.7.0 predates GCC 13 dropping the
        transitive <cstdint> include, so src/emitterutils.cpp aborts on the
        book's GCC 15 with "'uint16_t' was not declared in this scope".
        0.7.0 stays pinned (it is the generation Calamares 3.3 was written
        against), so the stage must add the header the compiler points at.
        The grep guard keeps it a no-op if a future bump already ships it.
        """
        body = self._fn(self._inner(content), 'build_commands_yaml_cpp')
        assert '#include <cstdint>' in body, \
            'yaml-cpp 0.7.0 must gain the <cstdint> include that ' \
            'emitterutils.cpp needs under GCC 15 (nightly lg3d #57)'
        assert 'src/emitterutils.cpp' in body
        assert 'grep -q' in body, \
            'the include patch must be guarded so a re-run or a future ' \
            'version that already ships it stays a no-op'

    def test_calamares_flags_match_its_cmakelists(self, content):
        body = self._fn(self._inner(content), 'build_commands_calamares')
        for flag in ('-D WITH_QT6=ON', '-D WITH_QML=OFF',
                     '-D WITH_PYTHON=OFF', '-D BUILD_CRASH_REPORTING=OFF',
                     '-D INSTALL_POLKIT=ON', '-D INSTALL_CONFIG=ON',
                     '-D BUILD_TESTING=OFF'):
            assert flag in body, f'calamares cmake lost {flag}'
        assert '-D CMAKE_INSTALL_LIBDIR=lib' in body, \
            'the partition plugin path must not depend on a lib64 libdir'

    def test_kf6_qml_bearing_frameworks_disable_their_qml_plugin(self, content):
        """kcoreaddons and ki18n must turn their QML plugin OFF.

        Nightly lg3d #55 aborted the calamares-build stage at kcoreaddons
        with 'Failed to find required Qt component "Qml"'.  The trimmed
        Qt6 above deliberately skips qtdeclarative (no Qml/Quick), but
        kcoreaddons 6.17 defaults KCOREADDONS_USE_QML=ON and ki18n
        defaults BUILD_WITH_QML=ON, each of which makes find_package(Qt6
        ... Qml) REQUIRED.  Nothing in this chain consumes the QML
        plugins - Calamares is built WITH_QML=OFF and kpmcore links only
        the C++ KF6 libraries - so both flags must be OFF, mirroring
        Calamares' own WITH_QML=OFF.

        book_install invokes the build-commands function with no
        positional arguments, so the flags cannot live in a shared
        build_commands_kf6 keyed off "$1"; each framework needs its own
        wrapper that forwards the flag to _kf6_cmake.
        """
        inner = self._inner(content)
        assert '_kf6_cmake -D KCOREADDONS_USE_QML=OFF' in inner, \
            'kcoreaddons must disable its QML plugin (nightly lg3d #55)'
        assert '_kf6_cmake -D BUILD_WITH_QML=OFF' in inner, \
            'ki18n must disable its QML plugin (nightly lg3d #55)'
        # The shared helper forwards its extra flags to cmake.
        helper = self._fn(inner, '_kf6_cmake')
        assert '"$@"' in helper, \
            '_kf6_cmake must forward per-package flags to cmake'
        # kwidgetsaddons has no QML option and keeps the flagless path.
        assert 'build_commands_kf6() { _kf6_cmake; }' in inner

    def test_polkit_qt_uses_the_books_qt6_flag(self, content):
        """The book's flag is -D QT_MAJOR_VERSION=6, not -DWITH_QT6=ON.

        Only the former makes polkit-qt install libpolkit-qt6-*-1.so and
        PolkitQt6-1Config.cmake, which is what kpmcore's
        find_package(PolkitQt6-1 REQUIRED) resolves.
        """
        body = self._fn(self._inner(content), 'build_commands_polkit_qt_1')
        assert '-D QT_MAJOR_VERSION=6' in body
        assert 'WITH_QT6' not in body, \
            'polkit-qt has no WITH_QT6 option; that flag is Calamares\''
        book = self._book('polkit-qt-1')
        if book is not None:
            assert '-D QT_MAJOR_VERSION=6' in book, \
                'the book changed how it selects the Qt major version'

    def test_book_commands_stay_faithful(self, content):
        """Cross-check the book-backed packages against the vendored pages.

        A literal copied from the code under test cannot catch a typo in
        it (nightly #232's unix_checkpwd), so the expected text comes
        from the book whenever the book is vendored.
        """
        inner = self._inner(content)
        expected = {
            'build_commands_popt': ['./configure --prefix=/usr '
                                    '--disable-static'],
            'build_commands_dosfstools': ['--enable-compat-symlinks',
                                          '--mandir=/usr/share/man'],
            'build_commands_gptfdisk': ["sed -i 's|ncursesw/||' "
                                        'gptcurses.cc',
                                        "sed -i 's|sbin|usr/sbin|' Makefile"],
            'build_commands_parted': ['do_version (PedDevice** dev, '
                                      'PedDisk** diskp)'],
        }
        for fn, fragments in expected.items():
            body = self._fn(inner, fn)
            for fragment in fragments:
                assert fragment in body, f'{fn} lost {fragment!r}'
        gptfdisk_book = self._book('gptfdisk')
        if gptfdisk_book is not None:
            assert 'convenience' in gptfdisk_book, \
                'the book no longer ships a gptfdisk convenience patch'
        popt_book = self._book('popt')
        if popt_book is not None:
            assert './configure --prefix=/usr --disable-static' in popt_book

    def test_parted_disables_device_mapper(self, content):
        """nightly #54: parted 3.6 defaults to --enable-device-mapper and its
        configure aborts with "libdevmapper could not be found" when the
        library is absent.  LVM2 is only the book's *recommended* dependency
        and no stage builds device-mapper, so the flag must be disabled
        explicitly rather than left to the default.
        """
        body = self._fn(self._inner(content), 'build_commands_parted')
        assert '--disable-device-mapper' in body, \
            'parted must be configured without device-mapper; no stage ' \
            'builds libdevmapper, so the default --enable-device-mapper ' \
            'aborts configure (nightly #54)'

    def test_optional_offline_doc_passes_are_deliberately_absent(self, content):
        """texlive is dropped from the sources and no stage installs
        doxygen, so the books' optional documentation passes would only
        fail offline.  Their absence must stay a decision, not an accident.
        """
        code = self._code(content)
        for tool in ('makeinfo', 'texi2pdf', 'doxygen'):
            assert tool not in code, \
                f'{tool} cannot run offline; remove it or vendor it'
        parted_book = self._book('parted')
        if parted_book is not None:
            assert 'makeinfo' in parted_book, \
                'the book dropped the parted doc pass this test guards'

    def test_dosfstools_docdir_is_derived_not_hardcoded(self, content):
        """The book hardcodes dosfstools-4.2; a version bump must not
        leave the stage installing docs under a stale directory name.
        """
        body = self._fn(self._inner(content), 'build_commands_dosfstools')
        assert '--docdir="/usr/share/doc/$srcname"' in body
        assert 'docdir=/usr/share/doc/dosfstools-' not in body

    def test_prerequisites_never_list_what_the_stage_builds(self, content):
        """nightly #183: blfs-libs verified its own pcre2 and aborted.

        Everything verify_prerequisites demands must already be installed
        by an earlier stage of a desktop profile - cmake by blfs-base,
        ninja by lfs-system, dbus and openssl by blfs-libs, polkit by
        display-manager, blkid and sqlite3 by LFS chapter 8.  The two
        probe lists are asserted exactly, so adding a module this stage
        builds itself fails here rather than in CI.
        """
        body = self._fn(self._inner(content), 'verify_prerequisites')
        listed = re.search(r'for pc in ([^;]+); do', body)
        assert listed, 'verify_prerequisites must probe a pkg-config list'
        assert listed.group(1).split() == [
            'blkid', 'dbus-1', 'openssl', 'sqlite3', 'polkit-gobject-1']
        assert re.findall(r'have_cmd (\w+)', body) == ['cmake', 'ninja']
        assert 'exit 1' in body

    def test_patch_application_is_never_silent(self, content):
        """A missing patch must warn and a failing one must abort."""
        inner = self._inner(content)
        for fn in ('build_commands_gptfdisk',
                   'build_commands_extra_cmake_modules'):
            body = self._fn(inner, fn)
            assert 'patched=0' in body and 'patched=1' in body, \
                f'{fn} does not track whether a patch was applied'
            assert 'log_warning' in body, \
                f'{fn} silently builds an unpatched tree'
            assert 'return 1' in body, \
                f'{fn} swallows a patch that failed to apply'

    def test_custom_sources_pin_the_unpaged_packages(self):
        content = self.SOURCES.read_text()
        for url in self.PINS:
            assert content.count(url) == 1, \
                f'{url} must be pinned exactly once in custom-sources.list'

    def test_shellcheck_clean_outer_and_inner(self, content):
        try:
            subprocess.run(['shellcheck', '--version'],
                           capture_output=True, check=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            pytest.skip('shellcheck not installed')
        result = subprocess.run(['shellcheck', str(self.SCRIPT)],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stdout
        with tempfile.NamedTemporaryFile(
                mode='w', suffix='.sh', delete=False) as tmp:
            tmp.write(self._inner(content))
            tmp_path = tmp.name
        try:
            result = subprocess.run(['shellcheck', tmp_path],
                                    capture_output=True, text=True)
            assert result.returncode == 0, \
                f'shellcheck failed on the inner payload:\n{result.stdout}'
        finally:
            os.unlink(tmp_path)


class TestSysvinitLiveBootGuardrails:
    """The 0.57.4 sysvinit live ISOs booted to a silent dead console.

    Three independent holes combined into one unbootable image, and none
    of them could fail a build on its own:

    1. lfs/06a wrote a non-book inittab whose `sysinit:/etc/init.d/rcS`
       line pointed at a file the LFS design never ships.  Upstream
       lfs-bootscripts drives the S stage with `rc S` (the rc dispatcher
       run over the rcS.d S* symlinks), not an rcS script, so the whole S
       stage (mountvirtfs, checkfs, mountfs, udev, console) never ran.  A
       prior fix fabricated rcS in the vendored tree, but the build
       consumes the downloaded lfs-bootscripts tarball, not that tree, so
       it never reached the image and the fatal rcS gate then aborted the
       stage outright (nightly #95).  lfs/06a now writes the book's
       `si::sysinit:/etc/rc.d/init.d/rc S` and gates on the rc dispatcher.
    2. mksquashfs excluded `dev/*`, so the packed rootfs had an empty
       /dev: after switch_root there was no /dev/console and the boot
       went completely silent.
    3. The live root is a read-only squashfs with no writable overlay,
       so even a correct rcS would fail on the first write.

    tools/qemu-boot-smoke.sh accepted the initramfs' own pre-switch_root
    "Mounting root:" line as proof of userspace, which is why the CI gate
    passed on images that never ran init.  These guardrails assert the fix
    against the stage scripts' text so the failure class cannot silently
    return.
    """

    RCS = Path('bootscripts/lfs-bootscripts-20250827/lfs/init.d/rcS')
    MAKEFILE = Path('bootscripts/lfs-bootscripts-20250827/Makefile')
    INIT = Path('lfs/06a-init-system.sh')
    INSTALLER = Path('final/14-create-installer.sh')
    LIVE = Path('final/15-create-live-system.sh')
    INITRAMFS = Path('final/12-create-initramfs.sh')
    SMOKE = Path('tools/qemu-boot-smoke.sh')
    KERNEL_CONFIGS = (
        Path('config/kernel-config'),
        Path('config/kernel-config-arm64'),
        Path('config/kernel-config-audio-studio'),
        Path('config/kernel-config-gnu-free'),
    )

    def test_inittab_uses_book_rc_s_sysinit(self):
        """inittab must drive the S stage via `rc S` (LFS book 12.4 9.6.2).

        Upstream lfs-bootscripts ships no rcS script; the S stage is the
        rc dispatcher run with the S argument over the rcS.d S* symlinks.
        The vendored tree must not fabricate an rcS the build never uses.
        """
        code = self.INIT.read_text()
        assert 'si::sysinit:/etc/rc.d/init.d/rc S' in code, \
            'lfs/06a inittab no longer uses the book rc S sysinit line'
        assert 'si::sysinit:/etc/init.d/rcS' not in code, \
            'lfs/06a still points sysinit at a non-existent rcS'
        assert not self.RCS.exists(), \
            'vendored bootscripts fabricate an rcS the build never uses'
        assert 'lfs/init.d/rcS' not in self.MAKEFILE.read_text(), \
            'vendored Makefile still installs a fabricated rcS'

    def test_init_stage_fails_when_rc_dispatcher_missing(self):
        """A missing rc dispatcher after install must abort the stage."""
        code = self.INIT.read_text()
        assert 'lfs-bootscripts installed but /etc/rc.d/init.d/rc is missing' \
            in code, 'lfs/06a lost its fatal rc-dispatcher post-install gate'

    def test_iso_stages_pack_static_dev_nodes(self):
        """Both ISO stages must create /dev nodes and stop excluding them."""
        for script in (self.INSTALLER, self.LIVE):
            code = script.read_text()
            assert '"dev/*"' not in code, \
                f'{script} still excludes dev/* from the squashfs'
            assert 'console c 5 1' in code, \
                f'{script} does not create the /dev/console node'
            assert 'mknod -m' in code, \
                f'{script} no longer creates static /dev nodes'

    def test_initramfs_stacks_overlay_on_live_squashfs(self):
        """The live root must be a writable overlay, not the ro squashfs."""
        code = self.INITRAMFS.read_text()
        assert 'mount -t overlay overlay' in code, \
            'initramfs no longer stacks an overlayfs on live.squashfs'
        assert 'upperdir=/live/rw/upper' in code, \
            'overlay has no writable upper dir'
        assert 'move /mnt /sysroot/media/live' in code, \
            'boot media is not moved under /sysroot before switch_root'

    def test_kernel_configs_enable_overlayfs(self):
        """overlayfs must be built in or the initramfs mount fails."""
        for cfg in self.KERNEL_CONFIGS:
            assert 'CONFIG_OVERLAY_FS=y' in cfg.read_text(), \
                f'{cfg} does not enable CONFIG_OVERLAY_FS'

    def test_kernel_configs_enable_tmpfs_for_live_overlay(self):
        """The overlay's writable upper/work layer lives on a tmpfs.

        final/12 stacks a tmpfs-backed overlayfs over the read-only
        live.squashfs, so `mount -t tmpfs` must succeed before switch_root.
        CONFIG_OVERLAY_FS alone is not enough: CONFIG_TMPFS is a separate
        symbol that lfs/08's `make olddefconfig` leaves unset when the
        fragment does not name it, and only the gnu-free fragment carried it.
        The other three live fragments enabled overlayfs without tmpfs, so
        the built kernel had no tmpfs, the initramfs printed "Failed to
        mount the live overlay tmpfs" and dropped to a shell -- the systemd
        leg of nightly lg3d #95.  Every fragment that enables overlayfs for
        the live path must enable tmpfs too.
        """
        for cfg in self.KERNEL_CONFIGS:
            text = cfg.read_text()
            assert 'CONFIG_OVERLAY_FS=y' in text, \
                f'{cfg} does not enable CONFIG_OVERLAY_FS'
            assert 'CONFIG_TMPFS=y' in text, \
                f'{cfg} enables overlayfs but not CONFIG_TMPFS, so the ' \
                f'live overlay upper/work layer cannot mount'

    def test_smoke_gate_requires_post_switch_root_marker(self):
        """The live gate must prove sysinit got past the script that fails.

        "Mounting virtual file systems" is the line mountvirtfs prints before
        it tries the cgroup2 mount, and "systemd[1]:" is printed by PID 1 from
        the very first unit onwards, so accepting either made the gate unable
        to fail: nightly 20261106 printed the abort and the gate said PASS.
        The gate now keys on a marker mountvirtfs only emits when every
        virtual filesystem -- /sys/fs/cgroup included -- mounted, and it
        rejects the abort markers outright.
        """
        code = self.SMOKE.read_text()
        assert 'init_took_over' not in code, \
            'qemu-boot-smoke still accepts the markers the aborting code prints'
        assert 'sysinit_completed' in code, \
            'qemu-boot-smoke lost its post-switch_root gate'
        assert 'Create symlinks in /dev targeting /proc' in code, \
            'the gate no longer matches a marker mountvirtfs prints only on success'
        assert 'grep -Eq "Mounting virtual file systems' not in code, \
            'the gate still treats the pre-abort status line as proof of init'


class TestLiveIsoCgroupSysinitGuardrails:
    """lg3d nightly 20261106: every live image aborted inside its own sysinit.

    Two stacked holes, both verified in the published squashfs, and neither
    one visible to a build-time check:

    1. The kernel had no cgroup support.  lfs/07 writes a
       `cgroup2 /sys/fs/cgroup' line into /etc/fstab for every profile and
       the book's mountvirtfs mounts it as the first rcS.d script, exiting 1
       when that fails; no kernel fragment named CONFIG_CGROUPS, so lfs/08's
       `make olddefconfig' resolved it to n and the shipped
       boot/config-6.16.1 read "# CONFIG_CGROUPS is not set".  sysvinit then
       stopped at "Press Enter to continue..." -- udev, S70console, LightDM
       and LG3D never ran -- and systemd logged "Failed to mount cgroup v1
       hierarchy" followed by "Freezing execution".
    2. The packed rootfs had no /sys/fs/cgroup at all.  final/14 and final/15
       excluded "sys/*" from mksquashfs, and a wildcard matching a directory
       prunes its whole subtree, so once sysfs was mounted the mkdir in (1)
       could only fail: mkdir inside a mounted sysfs returns EPERM, hence
       "mkdir: cannot create directory '/sys/fs/cgroup': Operation not
       permitted".  The same stages had already learned this lesson for
       dev/* and never applied it to the cgroup mountpoint.

    CI said PASS while it printed both lines, because
    tools/qemu-boot-smoke.sh keyed its gate on "Mounting virtual file systems"
    and "systemd[1]:" -- strings emitted by the code that dies one line later.
    These guardrails pin the fix and the now-honest gates.

    3. Fixing (1) and (2) only moves the wall one script further, to the three
       rcS.d scripts that read /etc/fstab.  Measured, not assumed: `mount
       --all --test-opts no_netdev` over the placeholders lfs/07 leaves there
       exits 64 with "unknown filesystem type '<fff>'", and `mount -n -o
       remount,ro /` on a squashfs-plus-tmpfs-overlay root exits 32 with
       "overlay: No changes allowed in reconfigure", which is checkfs' halt
       path.  The live tree therefore also has to disable those entries and
       carry /fastboot.
    """

    LIVE = Path('final/15-create-live-system.sh')
    INSTALLER = Path('final/14-create-installer.sh')
    KERNEL_STAGE = Path('lfs/08-build-kernel.sh')
    SYSTEM_CONFIG = Path('lfs/07-configure-lfs.sh')
    MOUNTVIRTFS = Path(
        'bootscripts/lfs-bootscripts-20250827/lfs/init.d/mountvirtfs')
    CHECKFS = Path('bootscripts/lfs-bootscripts-20250827/lfs/init.d/checkfs')
    MOUNTFS = Path('bootscripts/lfs-bootscripts-20250827/lfs/init.d/mountfs')
    NETWORK = Path('bootscripts/lfs-bootscripts-20250827/lfs/init.d/network')
    IFUP = Path('bootscripts/lfs-bootscripts-20250827/lfs/sbin/ifup')
    RC = Path('bootscripts/lfs-bootscripts-20250827/lfs/init.d/rc')
    SWAP = Path('bootscripts/lfs-bootscripts-20250827/lfs/init.d/swap')
    BOOTSCRIPT_LINKS = Path('bootscripts/lfs-bootscripts-20250827/Makefile')
    SMOKE = Path('tools/qemu-boot-smoke.sh')
    LG3D_WF = Path('.github/workflows/looking-glass.yml')
    NIGHTLY_WF = Path('.github/workflows/nightly.yml')

    KERNEL_CONFIGS = (
        Path('config/kernel-config'),
        Path('config/kernel-config-arm64'),
        Path('config/kernel-config-audio-studio'),
        Path('config/kernel-config-brax3'),
        Path('config/kernel-config-gnu-free'),
        Path('config/kernel-config-pinebook'),
    )

    # The chain config/kernel-config documents.  Every one is named because
    # olddefconfig resolves an unnamed symbol to n, and lfs/08 re-checks the
    # same list against the resolved .config.  This is the boot chain only:
    # BLFS 13.0 general/elogind requires CONFIG_CGROUPS at runtime and
    # rcS.d/S00mountvirtfs mounts cgroup2, so a silent drop boots nothing.
    # Anything outside that chain has no business here -- it would fail the
    # kernel stage for an option the books never asked for.
    CGROUP_SYMBOLS = (
        'CONFIG_CGROUPS', 'CONFIG_CGROUP_SCHED', 'CONFIG_FAIR_GROUP_SCHED',
        'CONFIG_CFS_BANDWIDTH', 'CONFIG_MEMCG', 'CONFIG_BLK_CGROUP',
        'CONFIG_CPUSETS', 'CONFIG_CGROUP_PIDS', 'CONFIG_CGROUP_DEVICE',
        'CONFIG_CGROUP_FREEZER', 'CONFIG_CGROUP_NET_PRIO',
        'CONFIG_CGROUP_NET_CLASSID', 'CONFIG_NAMESPACES', 'CONFIG_UTS_NS',
        'CONFIG_IPC_NS', 'CONFIG_PID_NS', 'CONFIG_NET_NS',
    )

    # The socket layer, named for the same mechanism and with the same
    # consequence as the cgroup chain: NET/UNIX/INET are plain booleans with no
    # default, so a fragment that does not name them gets NET=n out of
    # olddefconfig -- and a kernel with no net/ does not even register the
    # socket() syscall.  lg3d nightly #102 measured it (zero net/ objects in
    # build-kernel.log) and paid for it with systemd as PID 1 aborting on its
    # uevent netlink socket, i.e. an image that boots nothing.
    NET_SYMBOLS = (
        'CONFIG_NET', 'CONFIG_UNIX', 'CONFIG_INET',
    )

    # Fatal boot markers, in the order the 20261106 logs printed them.  Both
    # gates must reject every one of them.
    ABORT_MARKERS = (
        'Freezing execution',
        'Press Enter to continue',
        'FAILURE:',
        'unknown filesystem type',
        'Failed to mount cgroup',
    )

    # The exact mksquashfs call of each stage, so an ordering assertion cannot
    # lock onto the word inside some other command.
    PACK_CALL = {
        LIVE: 'mksquashfs "$LFS" "$SQUASHFS"',
        INSTALLER: 'mksquashfs "$LFS" "$ISO_ROOT/live.squashfs"',
    }

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    @classmethod
    def _fn(cls, content, name):
        """Body of one shell function, so a marker cannot hide in a comment."""
        body = content.split(f'{name}() {{', 1)[1]
        return body.split('\n}\n', 1)[0]

    @classmethod
    def _uefi_step(cls):
        """The lg3d UEFI smoke-test step body, comments stripped."""
        wf = cls.LG3D_WF.read_text()
        marker = 'Boot artifact in QEMU (smoke test - UEFI mode)'
        assert marker in wf, 'looking-glass.yml lost its UEFI smoke-test step'
        return cls._code(wf.split(marker, 1)[1].split('\n      - name:', 1)[0])

    def test_cgroup2_is_demanded_by_the_shipped_boot_scripts(self):
        """Why cgroup2 is boot-critical here, not an optional feature.

        The fstab line is written for every profile whatever the init system,
        and the book's mountvirtfs aborts the whole S stage when it cannot
        mount it.  A kernel without CONFIG_CGROUPS therefore boots nothing this
        repository ships, live or installed -- which is also why the fix has to
        cover every fragment and not only the lg3d one.
        """
        fstab = self._code(self.SYSTEM_CONFIG.read_text())
        # Column-aligned heredoc: the fs name is padded before the
        # mountpoint, so match the three fields, not one exact spelling.
        assert re.search(r'^cgroup2\s+/sys/fs/cgroup\s+cgroup2\s', fstab, re.M), \
            'lfs/07 no longer writes the cgroup2 line mountvirtfs depends on'
        mv = self._code(self.MOUNTVIRTFS.read_text())
        assert 'mkdir -p /sys/fs/cgroup' in mv, \
            'the vendored mountvirtfs no longer creates the cgroup mountpoint'
        assert 'mount -o nosuid,noexec,nodev /sys/fs/cgroup || failed=1' in mv, \
            'the vendored mountvirtfs no longer mounts cgroup2'
        assert 'if [ "${failed}" = 1 ]; then' in mv, \
            'mountvirtfs no longer aborts on a failed virtual filesystem'

    def test_every_kernel_fragment_names_the_cgroup_chain(self):
        """olddefconfig drops what the fragment does not name."""
        for cfg in self.KERNEL_CONFIGS:
            text = cfg.read_text()
            for symbol in self.CGROUP_SYMBOLS:
                assert f'{symbol}=y' in text, \
                    f'{cfg} lacks {symbol}=y; without CONFIG_CGROUPS the '\
                    f'cgroup2 mount fails and sysinit aborts'
            # Unprivileged user namespaces are deliberately off everywhere:
            # not needed to boot, and an attack surface.
            assert 'CONFIG_USER_NS=y' not in text, \
                f'{cfg} enables unprivileged user namespaces'
            # No book page requires POSIX message queues, yet lfs/08 used to
            # gate them: a fragment asking for an ungated-by-the-books symbol
            # hands the kernel stage a way to fail on nothing.
            assert 'CONFIG_POSIX_MQUEUE=y' not in text, \
                f'{cfg} requests CONFIG_POSIX_MQUEUE, which the LFS/BLFS '\
                f'books never require'

    def test_every_kernel_fragment_names_the_socket_layer(self):
        """A fragment that never says CONFIG_NET ships a kernel with no sockets.

        The mechanism is the one already proven for CONFIG_CGROUPS and
        CONFIG_EFI_STUB: olddefconfig resolves an unnamed symbol to its
        default, and NET/UNIX/INET have none.  Nightly #102 is the
        measurement, not a reading of the fragment -- that run compiled zero
        net/ objects and its systemd live ISO froze as PID 1 on the very first
        socket() call, so this is not a networking-feature request but the
        syscall table of a booting system.
        """
        for cfg in self.KERNEL_CONFIGS:
            text = cfg.read_text()
            for symbol in self.NET_SYMBOLS:
                assert f'{symbol}=y' in text, \
                    f'{cfg} lacks {symbol}=y; the kernel then has no '\
                    f'socket() syscall and PID 1 aborts on its netlink socket'

    def test_the_kernel_guard_only_judges_the_boot_chain(self):
        """CGUARD_SYMBOLS must stay a subset of the chain it documents.

        The guard fires per symbol the fragment requests, so a symbol outside
        the boot chain silently turns this stage's hard failure into a lottery
        on unrelated Kconfig dependencies.
        """
        code = self._code(self.KERNEL_STAGE.read_text())
        listed = re.search(r'CGUARD_SYMBOLS="([^"]*)"', code, re.S)
        assert listed, 'lfs/08 no longer declares CGUARD_SYMBOLS on one line'
        guarded = set(re.findall(r'CONFIG_[A-Z0-9_]+', listed.group(1)))
        assert guarded, 'CGUARD_SYMBOLS is empty'
        boot_chain = set(self.CGROUP_SYMBOLS) | set(self.NET_SYMBOLS)
        assert guarded <= boot_chain, \
            f'lfs/08 gates symbols outside the boot chain: ' \
            f'{sorted(guarded - boot_chain)}'
        # The socket layer belongs to the guarded set, not only to the
        # fragments: a NET silently dropped again must be repaired and then
        # reported, exactly like a dropped CONFIG_CGROUPS.
        assert set(self.NET_SYMBOLS) <= guarded, \
            'lfs/08 no longer guards the socket layer it just named'

    def test_kernel_stage_verifies_the_chain_survives_olddefconfig(self):
        """A fragment that asks for cgroups must not be silently overruled.

        The EFI_STUB and CONFIG_CGROUPS holes are the same mechanism: the
        stage copies the fragment to .config, runs olddefconfig, and never
        looks at the result.  Both build paths now compare the resolved
        .config against the fragment and fail the stage.
        """
        code = self._code(self.KERNEL_STAGE.read_text())
        assert 'CGUARD_SYMBOLS=' in code, \
            'lfs/08 lost the cgroup survival list'
        assert code.count('missing from the resolved .config') == 2, \
            'both kernel build paths must fail on a dropped symbol'
        # Cross-compile path: checked after its own olddefconfig.
        assert code.index('$MAKE_CMD olddefconfig') \
            < code.index('for sym in $CGUARD_SYMBOLS')
        # Generated chroot script: checked inside the payload, not outside.
        assert code.index('\nmake olddefconfig') \
            < code.index('for sym in ${CGUARD_SYMBOLS}')
        assert 'grep -q "^\\${sym}=y" /sources/.kernel-config' in code, \
            'the chroot guard must compare against the injected fragment' \
            ' and not expand early'

    # The cross-compile guard: from its first olddefconfig through the two
    # loops that repair and then judge.  Extracted from the shipped script so
    # the test exercises the real code, not a transcription of it.
    GUARD_BLOCK = re.compile(
        r'^    \$MAKE_CMD olddefconfig\n(?:.*\n)*?^    done\n'
        r'(?:.*\n)*?^    done\n', re.M)

    STUB_MAKE = """#!/bin/sh
[ "$1" = "olddefconfig" ] || exit 0
src=.config; [ -f "$src" ] || src=fragment
: > .config.new
while read -r line; do
    sym=${line#CONFIG_}; sym=${sym%%=*}
    case " ${DROP:-} " in *" $sym "*) continue ;; esac
    printf '%s\\n' "$line" >> .config.new
done < "$src"
if [ "${IGNORE_FORCE:-0}" != 1 ] && [ -f forced.txt ]; then
    while read -r f; do
        grep -qx "CONFIG_$f=y" .config.new || printf 'CONFIG_%s=y\\n' "$f" >> .config.new
    done < forced.txt
fi
mv .config.new .config
"""

    STUB_SCRIPTS_CONFIG = """#!/bin/sh
while [ "$#" -gt 1 ]; do
    [ "$1" = "--enable" ] && printf '%s\\n' "$2" >> "$PWD/forced.txt"
    shift 2
done
[ "${FAIL_SC:-0}" = 1 ] && exit 1
exit 0
"""

    # The log helpers, taken from the shipped script and nowhere else.  The
    # stage runs under `set -e', so a helper it calls without defining dies
    # with 127 -- a repair meant to save the ISO would instead lose it, and a
    # harness that supplied its own log_warning could never see that happen.
    LOGGER_DEFS = re.compile(r'^log_[a-z_]+\(\) \{.*\}$', re.M)

    def _shipped_loggers(self, code):
        defs = self.LOGGER_DEFS.findall(code)
        assert defs, 'lfs/08 no longer defines its log helpers one per line'
        return 'set -e\n' + '\n'.join(defs) + '\n'

    def test_the_kernel_stage_defines_every_logger_it_calls(self):
        """`set -e' turns a missing log helper into a lost image.

        This is the exact class of bug the behavioural guard below would have
        hidden: an undefined helper is a 127, and 127 under `set -e' ends the
        kernel stage -- no ISO at all, which is worse than a dead one.
        """
        code = self.KERNEL_STAGE.read_text()
        defined = set(re.findall(r'^(log_[a-z_]+)\(\)', code, re.M))
        called = set(re.findall(r'^\s*(log_[a-z_]+)\s+["\$\']', code, re.M))
        missing = sorted(called - defined)
        assert not missing, \
            f'lfs/08 calls {missing} but never defines them; with set -e the' \
            f'stage dies there and the build produces no image'

    def _run_cgroup_guard(self, tmp_path, drop, ignore_force, fail_sc='0'):
        """Play the shipped guard block against stubbed Kconfig tooling."""
        code = self.KERNEL_STAGE.read_text()
        match = self.GUARD_BLOCK.search(code)
        assert match, 'lfs/08 no longer holds one olddefconfig + repair + '\
            'judge block in the cross-compile path'
        for rel in ('scripts',):
            (tmp_path / rel).mkdir()
        (tmp_path / 'fragment').write_text(
            'CONFIG_CGROUPS=y\nCONFIG_MEMCG=y\nCONFIG_NAMESPACES=y\n'
            'CONFIG_PID_NS=y\n')
        make = tmp_path / 'make'
        make.write_text(self.STUB_MAKE)
        make.chmod(0o755)
        sc = tmp_path / 'scripts' / 'config'
        sc.write_text(self.STUB_SCRIPTS_CONFIG)
        sc.chmod(0o755)
        script = tmp_path / 'guard.sh'
        script.write_text(self._shipped_loggers(code) + match.group(0))
        script.chmod(0o755)
        env = dict(os.environ,
                   PATH=f'{tmp_path}{os.pathsep}{os.environ["PATH"]}',
                   KERNEL_CONFIG_SRC='fragment', MAKE_CMD='make',
                   CGUARD_SYMBOLS='CONFIG_CGROUPS CONFIG_MEMCG '
                                  'CONFIG_NAMESPACES CONFIG_PID_NS',
                   DROP=drop, IGNORE_FORCE=ignore_force, FAIL_SC=fail_sc)
        done = subprocess.run(['bash', str(script)], cwd=tmp_path, env=env,
                              capture_output=True, text=True)
        return done, (tmp_path / '.config').read_text()

    def test_cgroup_guard_repairs_before_it_fails_the_build(self, tmp_path):
        """A dropped symbol must be re-asserted, not buried -- no ISO lost.

        Dying in the kernel stage produces no artifact at all, which is worse
        than the dead ISO we had, so the guard repairs through the kernel's own
        scripts/config and resolves again.  This plays exactly that block with a
        make that drops CONFIG_CGROUPS: it must come back, the stage must pass,
        and the run must say it repaired.
        """
        done, resolved = self._run_cgroup_guard(tmp_path, 'CGROUPS', '0')
        assert done.returncode == 0, \
            f'the guard failed a build it could repair: {done.stderr}'
        assert 'forcing and resolving again' in done.stdout, \
            'the guard did not attempt the repair'
        assert 'CONFIG_CGROUPS=y' in resolved, \
            'the repair did not bring cgroup2 back into the resolved config'
        assert '1 boot-critical symbol(s)' in done.stdout, \
            'the guard counts argument pairs instead of symbols'

    def test_cgroup_guard_still_fails_when_repair_is_impossible(self, tmp_path):
        """Repair must not become a silent pass.

        When forcing cannot resolve the symbol, the kernel cannot mount cgroup2
        and boots nothing, so this is the one case where losing the build is
        the honest outcome.
        """
        drop = 'CGROUPS MEMCG NAMESPACES PID_NS'
        done, _ = self._run_cgroup_guard(tmp_path, drop, '1')
        assert done.returncode != 0, \
            'a kernel that cannot mount cgroup2 passed the guard'
        assert 'missing from the resolved .config' in done.stderr, \
            'the failure must name the symbol, not just die'

    def test_a_broken_repair_tool_does_not_cost_the_iso(self, tmp_path):
        """The repair may not add a new way to lose the build.

        It runs under `set -e', so a plain `./scripts/config' or `make
        olddefconfig' that returned non-zero would abort the stage somewhere it
        never used to abort -- trading a dead image for no image.  Forcing is
        therefore tolerant and the judge keeps the old, single failure path.
        """
        done, resolved = self._run_cgroup_guard(
            tmp_path, 'CGROUPS', '0', fail_sc='1')
        assert done.returncode == 0, \
            'the repair tools failing cost the stage the build: ' + done.stderr
        assert 'could not force them' in done.stdout, \
            'a tolerated repair said nothing about the error'
        assert 'CONFIG_CGROUPS=y' in resolved, \
            'the guard lost the symbol it was supposed to recover'

    def test_the_chroot_kernel_script_renders_to_valid_bash(self, tmp_path):
        """The native path writes a script into the chroot; render and check it.

        That here-document is escaped by hand, so a stray or doubled backslash
        can produce a file that only fails once the chroot runs it -- an hour
        into the build, with no image.  Expanding it here, with the same
        variables the stage sets, proves the shipped text is parseable.
        """
        code = self.KERNEL_STAGE.read_text()
        body = re.search(
            r'^cat >"\$LFS/build-kernel\.sh" <<EOF\n(.*?)\n^EOF$',
            code, re.M | re.S)
        assert body, ('lfs/08 no longer renders the chroot script from a EOF '
                      'here-document starting and ending at column 0')
        wrapper = tmp_path / 'wrap.sh'
        wrapper.write_text('cat > rendered.sh <<EOF\n' + body.group(1) +
                           '\nEOF\n')
        done = subprocess.run(
            ['bash', str(wrapper)], cwd=tmp_path,
            env=dict(os.environ, KERNEL_DIR='linux-6.16.1',
                     KERNEL_TARBALL='linux-6.16.1.tar.xz',
                     LOCKDOWN_MODE='none', MODULE_SIG_FORCE='0',
                     HARDEN_CMDS=':', MAKE_ARCH='x86_64',
                     KERNEL_VERSION='6.16.1',
                     CGUARD_SYMBOLS='CONFIG_CGROUPS CONFIG_MEMCG '
                                    'CONFIG_NAMESPACES CONFIG_PID_NS'),
            capture_output=True, text=True)
        assert done.returncode == 0, \
            'the here-document itself could not be rendered: ' + done.stderr
        rendered = (tmp_path / 'rendered.sh').read_text()
        # The symbol list must survive as words, not as an escaped mess.
        assert 'CONFIG_CGROUPS CONFIG_MEMCG CONFIG_NAMESPACES '\
            'CONFIG_PID_NS' in rendered, \
            'CGUARD_SYMBOLS did not expand into the generated script'
        # A single backslash is legitimate bash continuation; a doubled one is
        # escaping that leaked out of the here-document and into the script.
        assert '\\\\' not in rendered, \
            'the generated script carries doubled heredoc backslashes'
        check = subprocess.run(['bash', '-n', str(tmp_path / 'rendered.sh')],
                               capture_output=True, text=True)
        assert check.returncode == 0, \
            'the script written into the chroot is not valid bash: ' + \
            check.stderr

    def test_iso_stages_pack_the_cgroup_mountpoint(self):
        """The mountpoint must exist in the image; mkdir cannot create it."""
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert '"sys/*"' not in code, \
                f'{script} still excludes sys/*, which prunes sys/fs/cgroup'
            assert 'mkdir -p "$LFS/sys/fs/cgroup"' in code, \
                f'{script} does not create the cgroup2 mountpoint to pack'
            assert 'mountpoint -q "$LFS/sys"' in code, \
                f'{script} could pack a live sysfs mount instead of an empty '\
                f'mountpoint'

    def test_iso_stages_verify_the_packed_boot_paths(self):
        """mksquashfs exits 0 whatever its wildcards pruned, so check after.

        The stage already knows /dev must be packed statically; the reason the
        cgroup hole still reached a release is that nothing proved the packed
        tree afterwards.  One listing pass guards both.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert 'unsquashfs -no-progress -ls' in code, \
                f'{script} never inspects the squashfs it just packed'
            assert 'squashfs-root/sys/fs/cgroup' in code, \
                f'{script} does not require the cgroup mountpoint in the image'
            assert 'grep -qx "$need"' in code, \
                f'{script} checks the packed tree with a substring match'

    def test_a_wrong_type_dev_node_is_replaced_not_skipped(self):
        """`[ ! -e ]` is an existence test, and it shipped a placeholder node.

        Measured on the published lfs-0.57.4-lg3d-x86_64-sysvinit-20261125
        image (`unsquashfs -ll` on live.squashfs, the archive metadata, which
        is the only view a non-root unpack cannot distort):

            -rw-r--r-- root/root      0 2026-11-24 23:23 squashfs-root/dev/null
            crw------- root/root  5,  1 2026-11-25 00:12 squashfs-root/dev/console

        A stage that chroots into a tree with an empty /dev -- the base prefix
        cache is packed --exclude=./dev -- answers its own `>/dev/null`
        redirect by creating a regular file there, `-e` is then true, and the
        mknod that would have replaced it is skipped.  In the live root every
        `>/dev/null` copies that file up into the overlay's tmpfs instead of
        discarding the write.  The repair must stay tolerant: under `set -e` a
        failed `rm` would abort the stage, and losing the image is worse than
        shipping a degraded one.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert 'if [ -e "$LFS/dev/$node" ] && ' \
                   '[ ! -c "$LFS/dev/$node" ]; then' in code, \
                f'{script} still decides on existence alone, so a regular '\
                f'file at /dev/null is never replaced'
            assert '$SUDO rm -f "$LFS/dev/$node" || true' in code, \
                f'{script} removes the placeholder without tolerating a '\
                f'failed rm, which `set -e` would turn into a dead stage'
            assert code.index('rm -f "$LFS/dev/$node"') \
                < code.index('mknod -m "$mode"'), \
                f'{script} must clear the placeholder before it re-mknods'
            assert 'if [ ! -e "$LFS/dev/$node" ]; then' in code, \
                f'{script} lost the guard that keeps a healthy /dev untouched'

    def test_the_packed_dev_nodes_are_checked_by_type_not_only_by_name(self):
        """The name gate passed the 20261125 image whose /dev/null was a file.

        `-ls` prints names only, so `grep -qx squashfs-root/dev/null` is
        satisfied by a regular 0-byte file.  The gate has to read the archive
        metadata (`-ll`), which is also the one view that survives an unpack
        by a non-root user: a plain extraction cannot create device nodes at
        all, so `test -c` against an unpacked tree proves nothing.  Verified
        end to end against real archives -- the new gate exits 1 on the
        published image the old gate accepted, and exits 0 on an image whose
        six nodes are genuine character devices.

        The gate must also stay fail-soft.  An added `exit 1` is a hostage:
        it can stop an image that used to ship.  So an `unsquashfs -ll` that
        says nothing at all warns and defers to the name gate instead -- and
        the `|| true` on the assignment is load-bearing, because under
        `set -e` a failed command substitution aborts at the assignment and
        would leave the warning branch as unreachable dead code.  Measured:
        without `|| true` the fail-soft path exits 1.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert 'unsquashfs -no-progress -ll' in code, \
                f'{script} never reads the packed node types back'
            assert 'for need in console null; do' in code, \
                f'{script} no longer type-checks the two boot-critical nodes'
            assert 'grep -qE "^c.* squashfs-root/dev/${need}\\$"' in code, \
                f'{script} does not require a character device at the node'
            assert 'carries no character device at' in code, \
                f'{script} fails the type check without naming the reason'
            assert code.index(self.PACK_CALL[script]) \
                < code.index('unsquashfs -no-progress -ll'), \
                f'{script} reads the node types before it has packed one'
            ll_lines = [line for line in code.splitlines()
                        if line.startswith('LIVE_NODES=$(unsquashfs')]
            assert ll_lines, f'{script} never captures the -ll listing'
            assert ll_lines[0].rstrip().endswith('|| true'), \
                f'{script} assigns LIVE_NODES without `|| true`, so `set -e` ' \
                f'aborts at the assignment and an unsquashfs that said ' \
                f'nothing becomes a failed build instead of a warning'
            assert 'if [ -z "$LIVE_NODES" ]; then' in code, \
                f'{script} has no fail-soft branch, so the type gate is a ' \
                f'hostage that can stop shipping a working image'

    def test_the_fstab_scripts_of_the_sysinit_stage_are_the_wall(self):
        """Why /fastboot and the placeholder lines are boot-critical here.

        Pinning the vendored scripts, not our own code: rcS.d really runs
        these three, checkfs really halts when it cannot remount / read-only,
        and mountfs really deletes /fastboot in the same boot -- which is what
        makes shipping that file safe for an installed target.
        """
        links = self.BOOTSCRIPT_LINKS.read_text()
        for script in ('S20swap', 'S30checkfs', 'S40mountfs'):
            assert f'rc.d/rcS.d/{script}' in links, \
                f'the vendored bootscripts no longer install {script} in rcS.d'
        swap = self._code(self.SWAP.read_text())
        assert 'swapon -a' in swap, \
            'swap no longer reads /etc/fstab, the placeholder risk is gone'
        checkfs = self._code(self.CHECKFS.read_text())
        assert 'if [ -f /fastboot ]; then' in checkfs, \
            'checkfs lost the /fastboot switch our live image relies on'
        assert 'mount -n -o remount,ro /' in checkfs, \
            'checkfs no longer remounts / read-only before fsck'
        assert 'fsck ${options} -a -A -C -T' in checkfs, \
            'checkfs no longer fscks every fstab entry'
        assert checkfs.index('if [ -f /fastboot ]; then') \
            < checkfs.index('mount -n -o remount,ro /'), \
            'the /fastboot switch must short-circuit before the fatal remount'
        assert 'wait_for_user' in checkfs and 'init.d/halt start' in checkfs, \
            'checkfs no longer parks and halts on a failed remount'
        mountfs = self._code(self.MOUNTFS.read_text())
        assert 'mount --all --test-opts no_netdev' in mountfs, \
            'mountfs no longer mounts every fstab entry'
        assert 'rm -f /fastboot /forcefsck' in mountfs, \
            'mountfs no longer clears /fastboot, so an installed target '\
            'would skip its fsck forever'

    def test_iso_stages_neutralize_the_installer_fstab_for_live_media(self):
        """The live root must not obey an fstab written for an installed disk.

        lfs/07 leaves `/dev/<xxx> / <fff>' and `/dev/<yyy> swap' as installer
        placeholders and Calamares regenerates the file on the target, so on
        the media those two lines are just two devices that do not exist --
        enough for S20swap, S30checkfs and S40mountfs to fail and for rc to
        park the boot at "Press Enter to continue...".
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert '$SUDO touch "$LFS/fastboot"' in code, \
                f'{script} does not give the live root the /fastboot switch'
            assert '^(/dev/<[^>]+>[[:space:]].*)|# live media: \\1|' in code, \
                f'{script} no longer comments the installer fstab '\
                f'placeholders out'
            # The rewrite has to happen to the tree being packed, so it must
            # sit between the mountpoint block and mksquashfs.
            assert code.index('touch "$LFS/fastboot"') \
                < code.index(self.PACK_CALL[script]), \
                f'{script} edits the fstab after packing the rootfs'

    def test_iso_stages_verify_the_packed_fstab_and_fastboot(self):
        """The same lesson as the -e wildcards: prove it inside the image.

        A stage that edits $LFS and never reads the squashfs back is how the
        cgroup hole reached a release, so this gate checks the packed file,
        not the tree it was built from.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert 'squashfs-root/fastboot' in code, \
                f'{script} does not require /fastboot in the packed rootfs'
            assert "grep -q '^/dev/<'" in code, \
                f'{script} cannot fail on an image that still carries the '\
                f'installer placeholders'
            assert 'unsquashfs -no-progress -cat' in code, \
                f'{script} inspects the packed fstab with no -cat call'
            assert code.index(self.PACK_CALL[script]) \
                < code.index('unsquashfs -no-progress -cat'), \
                f'{script} reads the fstab before it has packed one'

    def test_runlevel_five_does_not_configure_a_named_interface(self):
        """The wall after the fstab one: rc5.d/S20network.

        blfs/30 puts the live image in runlevel 5, where the book's network
        script runs ifup for every /etc/sysconfig/ifconfig.* -- by IFACE name,
        which lfs/07 hardcodes to eth0 while udev renames the NIC.  ifup's
        status is the script's exit status, and rc parks on it, so the packed
        tree has to leave every interface inert with the book's own ONBOOT
        switch instead of a deviating script.
        """
        rc = self._code(self.RC.read_text())
        assert 'export IN_BOOT=1' in rc, \
            'rc no longer marks boot, so the ifup ONBOOT guard is dead text'
        ifup = self._code(self.IFUP.read_text())
        assert '${IN_BOOT}" = "1" -a "${ONBOOT}" != "yes"' in ifup, \
            'ifup no longer guards on ONBOOT when booting'
        assert '!= "yes" ]; then\n   exit 0' in ifup, \
            'the ONBOOT guard must exit 0 before any device is touched'
        network = self._code(self.NETWORK.read_text())
        start = network.split('start)')[1].split(';;')[0]
        assert '/sbin/ifup ${interface}' in start, \
            'the network script no longer brings interfaces up by name'
        after = start.split('/sbin/ifup ${interface}')[1]
        assert 'exit' not in after and '||' not in after, \
            'the network script must hand ifup status back to rc, not '\
            'swallow it'
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert "sed -E 's|^ONBOOT=yes|ONBOOT=no|'" in code, \
                f'{script} lets an interface auto-start on the live media'
            assert 'grep -q \'^ONBOOT=yes\'' in code, \
                f'{script} does not require an inert interface in the image'

    def test_live_cmdline_puts_the_serial_console_last(self):
        """The LAST console= names /dev/console, and the CI gates read that.

        Kernel messages are mirrored to every registered console, but init,
        the rc.d scripts and the initramfs write to /dev/console only -- so
        with tty0 last, the serial log a gate greps holds nothing but the
        bootloader's own text.  That is how a permanently blind UEFI step was
        written in good faith.
        """
        live = self._code(self.LIVE.read_text())
        assert 'LIVE_CONSOLE="console=tty0 console=ttyS0,115200n8"' in live, \
            'final/15 must name the serial console last so /dev/console is it'
        assert live.count('${LIVE_CONSOLE}') >= 4, \
            'both isolinux labels and both grub menuentries need the console '\
            'parameters'
        installer = self._code(self.INSTALLER.read_text())
        assert 'CONSOLE_ARGS="console=tty0 console=ttyS0,115200n8"' in installer, \
            'final/14 x86_64 must name the 16550 last'
        assert 'CONSOLE_ARGS="console=tty0 console=ttyAMA0,115200"' in installer, \
            'final/14 aarch64 must name the PL011/AMA serial last'
        assert installer.count('${CONSOLE_ARGS}') >= 4, \
            'both final/14 bootloaders need the console parameters'

    def test_smoke_gate_rejects_sysinit_aborts(self):
        """A gate that only looks for positive text cannot see an abort."""
        code = self.SMOKE.read_text()
        aborted = self._fn(code, 'boot_aborted')
        for marker in self.ABORT_MARKERS:
            assert marker in aborted, \
                f'qemu-boot-smoke no longer rejects {marker!r}'
        completed = self._fn(code, 'sysinit_completed')
        assert 'Create symlinks in /dev targeting /proc' in completed, \
            'the pass marker must be one mountvirtfs only prints on success'
        assert 'Mounting virtual file systems' not in completed, \
            'the gate accepts the line printed before the fatal mount'
        # The live path must reject the abort before it can pass.
        assert code.index('if boot_aborted; then') \
            < code.index('if sysinit_completed; then')

    def test_lg3d_uefi_gate_reads_the_userspace_stream(self):
        """The UEFI step must see the init's writes, not only GRUB's."""
        step = self._uefi_step()
        for marker in self.ABORT_MARKERS:
            assert marker in step, \
                f'the UEFI gate no longer rejects {marker!r}'
        assert 'Create symlinks in /dev targeting /proc' in step, \
            'the UEFI gate must accept a marker only a healthy sysinit prints'
        assert 'error: file .* not found' in step, \
            'the UEFI gate lost the exact GRUB error the shipped ISO showed'

    @classmethod
    def _step(cls, name):
        """One looking-glass.yml step body, comments stripped."""
        wf = cls.LG3D_WF.read_text()
        assert name in wf, f'looking-glass.yml lost its {name!r} step'
        return cls._code(wf.split(name, 1)[1].split('\n      - name:', 1)[0])

    @staticmethod
    def _abort_decisions(step_body):
        """Only the `if grep` lines that can fail a boot gate.

        A marker that survives in the step's reporting grep or in an echo
        fails nothing, so the guard reads the decision lines alone.  Measured
        while writing it: dropping 'Freezing execution' from the BIOS gate's
        abort grep left a whole-step assertion green, because the same string
        also sits in the excerpt grep that only prints.
        """
        lines = [ln for ln in step_body.splitlines()
                 if ln.strip().startswith('if grep -aqE') and '"$LOG"' in ln]
        assert lines, 'this boot gate has no abort decision line'
        return '\n'.join(lines)

    def test_lg3d_bios_firmware_gate_runs_the_shipped_bootloader(self):
        """The BIOS media path needs a gate that executes isolinux.

        tools/qemu-boot-smoke.sh passes -kernel/-initrd, which is faster and
        more deterministic but never reads the El Torito BIOS entry: an ISO
        whose payload cannot load its own core (the ldlinux.c32 class) or a
        cfg that cannot boot its default label stayed green there.  This step
        boots the media the way a BIOS machine does.
        """
        step = self._step('Boot the ISO through the BIOS firmware')
        assert '-cdrom "$ISO_PATH"' in step, \
            'the BIOS gate must boot the ISO as media'
        assert '-kernel' not in step, \
            'the BIOS gate bypasses the firmware with -kernel again'
        assert '-boot order=d' in step, \
            'the BIOS gate must select the CD as the boot device'
        decide = self._abort_decisions(step)
        for marker in self.ABORT_MARKERS:
            assert marker in decide, \
                f'the BIOS firmware gate no longer rejects {marker!r}'
        assert 'Create symlinks in /dev targeting /proc' in step, \
            'the BIOS firmware gate must accept a healthy-sysinit marker'

    def test_the_three_boot_gates_share_one_abort_list(self):
        """One stream, three judges, no gate weaker than the others.

        The abort markers were each written from a published image that a
        gate called success.  A list that drifts between
        tools/qemu-boot-smoke.sh, the UEFI step and the BIOS firmware step
        reopens exactly the class its author recorded.
        """
        judges = {
            'qemu-boot-smoke': self._fn(
                self._code(self.SMOKE.read_text()), 'boot_aborted'),
            'uefi': self._abort_decisions(
                self._step('Boot artifact in QEMU (smoke test - UEFI mode)')),
            'bios-firmware': self._abort_decisions(
                self._step('Boot the ISO through the BIOS firmware')),
        }
        for marker in self.ABORT_MARKERS:
            for who, text in judges.items():
                assert marker in text, \
                    f'{who} no longer rejects {marker!r}'

    def test_lg3d_hybrid_gate_requires_every_layout_record(self):
        """Hybrid is a deliverable, so its structure is a gate not a report.

        Measured on the published lg3d-nightly-20261106 image: xorriso
        reports "Boot record : El Torito , MBR isohybrid cyl-align-on GPT"
        and fdisk lists an "ef EFI" partition.  The gate therefore passes on
        the current recipe and would have gone red on the BIOS-only image
        this repository shipped for eight months.
        """
        step = self._step('Verify the ISO is BIOS+UEFI hybrid')
        assert 'report_system_area as_plain' in step, \
            'the hybrid gate no longer reads the system area'
        # The requirement list, not the step's prose: 'GPT' also appears in
        # the closing echo, so a whole-step match would stay green after the
        # requirement itself was dropped.
        assert 'for want in "El Torito" "MBR isohybrid" "GPT"; do' in step, \
            'the hybrid gate no longer requires all three boot records'
        assert '"ef EFI"' in step, \
            'the hybrid gate no longer requires an ESP in the hybrid MBR'
        assert 'exit 1' in step, 'the hybrid gate must fail, not warn'

    def test_iso_extraction_is_judged_on_files_not_on_xorriso_status(self):
        """An isohybrid image makes xorriso exit 32 while it restores everything.

        Measured on the published lg3d-nightly-20261106 image with xorriso
        1.5.8: libburn warns "ISO image size 730080s larger than readable
        size 192344s" -- the hybrid MBR/GPT describes the USB-sized target,
        not the .iso file -- and returns 32 although both requested files
        landed.  Judging that status rejected the very images this gate
        exists to boot, with "Could not extract kernel/initrd".
        """
        fn = self._fn(self._code(self.SMOKE.read_text()), 'extract_iso_pair')
        assert '[ -s "$WORKDIR/vmlinuz" ] && [ -s "$WORKDIR/initrd.img" ]' \
            in fn, 'the layout probe must judge the extracted files'
        assert 'rm -f "$WORKDIR/vmlinuz" "$WORKDIR/initrd.img"' in fn, \
            'a stale file from an earlier candidate could fake a hit'

    def test_guest_console_is_captured_without_a_controlling_tty(self):
        """-nographic wrote nothing once the gate redirected stdout to a file.

        Measured on a Fedora 44 host with qemu 9.x: the same invocation with
        `-nographic >$LOG 2>&1` left the log at 0 bytes while
        `-display none -serial file:$LOG` captured 364 lines up to the
        initramfs shell, so the gate failed a media that was running with
        "Kernel never produced any output".
        """
        code = self._code(self.SMOKE.read_text())
        assert '-nographic' not in code, \
            'qemu-boot-smoke is back on -nographic, the form measured blind'
        assert '-serial file:"$LOG"' in code, \
            'the guest console must reach the log through -serial file:'

    def test_publishing_workflows_upload_before_their_smoke_tests(self):
        """No gate may ever hold the power to delete a produced ISO.

        This is the inverse of what the test asserted before lg3d nightly
        #102, and the night is the measurement: the systemd leg ran all 36
        stages and wrote lfs-0.57.4-lg3d-x86_64-systemd-20261107.iso (1.4 GB,
        logged by the builder itself), the BIOS smoke step then failed on the
        dead sysinit, and the upload -- which sat behind the gate and so
        inherited the job's implicit success() -- was skipped.  create-release
        found no release-artifacts-* to download and no lg3d-nightly-20261107
        release exists, while #105 and #106 each published two ISOs.

        A non-bootable image is a bad outcome; producing nothing is the
        forbidden one, so the artifact leaves the job before anything boots
        it.  The gate keeps its teeth where they belong: it still runs after
        the upload and still fails the leg.
        """
        for wf_path in (self.LG3D_WF, self.NIGHTLY_WF):
            wf = wf_path.read_text()
            upload = wf.index('- name: Upload release artifacts')
            for smoke in ('- name: Boot artifact in QEMU (smoke test - BIOS mode)',
                          '- name: Boot artifact in QEMU (smoke test - UEFI mode)',
                          '- name: Boot artifact in QEMU (smoke test)'):
                if smoke in wf:
                    assert upload < wf.index(smoke), \
                        f'{wf_path} lets a boot gate decide whether the ISO '\
                        f'is handed over at all'
            assert upload < wf.index('  create-release:'), \
                f'{wf_path} must upload before create-release downloads'

    def test_release_upload_survives_a_failing_step_and_a_budget_kill(self):
        """The upload step must not inherit success() from the build either.

        `if: always()' is what keeps a leg that finished writing its ISO and
        then died in a verification step from losing the artifact, and what
        lets a job killed by the 5h30m budget still hand over the image it
        completed.  Both halves are measured in CI, not read out of the
        syntax reference: proof run 42365666492 job D guarded the upload
        `if: '!cancelled()'` in a job killed by its own timeout-minutes and
        uploaded nothing, so '!cancelled()' is FALSE on a cancelled job;
        proof run 42365844687 job E shipped the artifact from the same budget
        kill under `if: always()', and its job G covered the red-step case.
        The same run's job F lost the artifact again as soon as
        `&& steps.build.outcome != 'cancelled'` was appended, so that clause
        is forbidden too.

        Paired with create-release's unconditional `if: always()': excluding
        cancelled runs there was the same artifact killer one step removed.
        Publishing nothing is prevented by the artifact probe inside
        create-release (found=false skips the release), not by these two
        conditions, so loosening them cannot create an empty release.
        """
        for wf_path in (self.LG3D_WF, self.NIGHTLY_WF):
            wf = wf_path.read_text()
            upload_step = wf[wf.index('- name: Upload release artifacts'):]
            upload_step = upload_step.split('\n      - name:', 1)[0]
            assert 'if: always()' in upload_step, \
                f'{wf_path} uploaded artifacts only on an all-green leg'
            assert "if: '!cancelled()'" not in upload_step, \
                f'{wf_path} guards the upload with the condition measured to '\
                f'be false on a cancelled job (proof 42365666492 job D)'
            assert "steps.build.outcome != 'cancelled'" not in upload_step, \
                f'{wf_path} re-adds the build-outcome clause that lost the '\
                f'artifact in proof 42365844687 job F'
            release = wf[wf.index('  create-release:'):]
            assert "if: needs.build-profiles.result != 'cancelled'" not in release, \
                f'{wf_path} discards uploaded artifacts when a leg is cancelled'
            assert 'if: always()' in release, \
                f'{wf_path} no longer publishes whatever a run completed'


class TestNonInteractiveSudoInTests:
    """Garde-fou : un test ne doit jamais laisser sudo pouvoir demander un mot
    de passe.

    Mesuré sur cet arbre : `sudo chroot` sans -n a gelé la suite entière
    pendant 267 s.  sudo lisait son mot de passe sur /dev/tty, le processus
    de test était dans un groupe de processus en arrière-plan, donc le noyau
    l'a arrêté avec SIGTTIN (état T) ; ni le timeout=5 de l'appel ni la
    méthode `thread` de pytest-timeout ne peuvent réveiller ni tuer un
    processus arrêté, alors le run ne passait ni ne échouait.

    Seuls les cas d'intégration USB explicites, qui s'auto-skipent tant que
    l'opérateur ne passe pas --usb-device, gardent le droit d'invoquer sudo
    interactivement : un humain est alors présent pour s'authentifier, et
    retirer -n là ferait échouer le test au lieu de demander le mot de passe.
    """

    SUDO_RUN = re.compile(
        r"subprocess\.(?:run|call|check_output|Popen)\(\s*\[\s*'sudo'([^]]*)\]",
        re.S)

    OPT_IN_GUARD = 'usb_device'
    SELF_MARKER = 'class TestNonInteractiveSudoInTests:'

    def _sweepable(self, text):
        """Le texte hors des échantillons du garde-fou lui-même.

        Les samples plus bas sont précisément ce que le balayage doit
        attraper : les scanner dans ce fichier reviendrait à se déclarer
        coupable pour du texte qui n'est pas un appel.
        """
        head, sep, _tail = text.partition(self.SELF_MARKER)
        return head if sep else text

    @staticmethod
    def _enclosing_def(text, pos):
        """Le texte de la fonction contenant `pos`, ligne de `def` comprise."""
        starts = [m.start() for m in re.finditer(r'^\s*def ', text[:pos], re.M)]
        return text[starts[-1]:pos] if starts else ''

    def _offenders(self, text, name):
        bad = []
        for match in self.SUDO_RUN.finditer(text):
            if "'-n'" in match.group(1):
                continue
            if self.OPT_IN_GUARD in self._enclosing_def(text, match.start()):
                continue
            bad.append(name)
        return bad

    def test_every_sudo_call_in_a_test_is_non_interactive(self):
        """Aucun test exécuté inconditionnellement ne peut geler sur sudo."""
        offenders = []
        for py in sorted(Path(__file__).parent.rglob('*.py')):
            text = self._sweepable(py.read_text())
            offenders += self._offenders(text, py.name)
        assert not offenders, (
            f"{sorted(set(offenders))}: sudo sans '-n' demande un mot de "
            "passe sur /dev/tty et arrête le processus de test avec SIGTTIN")

    def test_sweep_can_detect_an_interactive_call(self):
        """Auto-contrôle : sans cette capacité, le garde-fou serait vert à vide."""
        sample = (
            "def test_x(self, temp_dir):\n"
            "    subprocess.run(['sudo', 'chroot', '/tmp/c', '/t.sh'],\n"
            "                   capture_output=True, timeout=5)\n")
        assert self._offenders(sample, 'sample.py') == ['sample.py'], \
            "le balayage ne voit pas un sudo interactif"
        fixed = sample.replace("['sudo',", "['sudo', '-n',")
        assert self._offenders(fixed, 'sample.py') == [], \
            "le balayage refuse un sudo déjà non interactif"

    def test_chroot_case_probes_before_using_sudo(self):
        """Le cas qui gelait doit sonder, sauter, et passer -n au chroot."""
        content = self._sweepable(Path(__file__).read_text())
        assert "['sudo', '-n', 'true']" in content, \
            "la sonde `sudo -n true` a disparu"
        assert "if probe.returncode != 0:\n            pytest.skip(" in content, \
            "le cas chroot ne saute plus quand sudo n'exige pas de mot de passe"
        assert "['sudo', '-n', 'chroot'" in content, \
            "l'appel chroot doit rester non interactif"
        assert "'sudo', 'chroot'" not in content, \
            "un appel `sudo chroot` interactif a été réintroduit"


class TestCachedPrefixBootReadinessGuardrails:
    """lg3d nightly #125: the image booted, and nothing in it could be used.

    Four defects, all measured on the published
    lfs-0.57.4-lg3d-x86_64-sysvinit-20261125.iso (unsquashfs over its
    live.squashfs, 1464352768 bytes), and none of them visible to a build-time
    check because the base prefix cache brings them in, not a stage:

    1. /dev/null was a regular file (`-rw-r--r-- root/root 0 ...
       squashfs-root/dev/null` next to five real character devices), so every
       redirect in the live session copied it up into the overlay instead of
       discarding the write.  blfs/28 ran `getent ... >/dev/null` inside the
       chroot of a tree whose /dev the cache had excluded.
    2. /etc/lightdm/lightdm.conf was the xfce one (`user-session=xfce`,
       `session-wrapper=/usr/bin/startxfce4`, `autologin-user=lfsuser`):
       blfs/08d is scheduled before build-kernel, so a cached build never runs
       it -- and the image ships no xfce.desktop for the autologin to find.
    3. /etc/init.d/lightdm execed `start-stop-daemon`, which ships with dpkg
       (0 occurrences among the 125641 entries) at /usr/sbin/lightdm, which
       does not exist (the package installs /usr/bin/lightdm).  rc5 ran a
       launcher that failed at once, so no greeter ever came up.
    4. 1094 of the 1660 files directly under /usr/bin and /usr/sbin were uid
       1002 -- the build user, who has no account in the image -- against 566
       root-owned ones, /etc/passwd was uid 1002, and
       /usr/bin/{su,passwd,pkexec} with /usr/sbin/unix_chkpwd were plain 0755.
       The cache is untarred as root and then chowned recursively
       (looking-glass.yml, "Restore base prefix cache"), and chown clears
       setuid: no account could authenticate and `pkexec calamares`, the only
       route to the installer (sudo is absent), could not escalate.

    Five more sat behind that screen, measured on the same listing once the
    greeter was reachable: no JVM on the session's PATH and no writable lg3d
    tree (5 and 6), two PAM rules naming modules the image does not ship (7 and
    8), and an SELinux configuration that could only deny (9).  The counts here
    are numeric ids: `unsquashfs -ll` resolves uids through the passwd of the
    host running it, and on the Fedora box that produced this listing uid 1001
    and 1002 are unrelated accounts, so the names it prints mean nothing.

    A tenth defect was the repair itself.  `find "$LFS" ... -uid "$BUILD_UID"
    -exec chown -h 0:0' also matches the starting point, so the directory the
    two stages write their ISO into became root-owned, and the final stage ended
    with `libburn : SORRY : Failed to open device (a pseudo-drive) : Permission
    denied' and exit 32 (20261129 installer.log, `Stage failed: installer (exit
    code: 32)').  The same reset, seen from the pack, is worse than a failed
    build: an unprivileged mksquashfs cannot read the root-owned 0600 and 0750
    members, does not fail, logs "Failed to read file X, creating empty file"
    (71 of them in that same log, among them etc/ssh/ssh_host_rsa_key,
    usr/sbin/mount.nfs, var/log/btmp and usr/libexec/ssh-keysign) and ships a
    hollow rootfs.  Both stages now pack and write as root and hand every
    product back.

    Everything pinned here repairs rather than refuses.  An added check is a
    hostage -- it can stop an image that used to ship -- so several of these
    tests execute the shipped blocks and assert the pack is still reached.
    """

    LIVE = Path('final/15-create-live-system.sh')
    INSTALLER = Path('final/14-create-installer.sh')
    DM_STAGE = Path('blfs/08d-build-display-manager.sh')
    LG3D_STAGE = Path('blfs/30-install-lg3d.sh')
    KNOWLEDGE_STAGE = Path('blfs/28-knowledge.sh')
    SELINUX_STAGE = Path('blfs/31-build-selinux.sh')
    HARDENING_STAGE = Path('blfs/15-security-hardening.sh')
    STAGE_DIRS = (Path('lfs'), Path('blfs'), Path('final'), Path('host'))

    # The exact mksquashfs call of each stage, so an ordering assertion cannot
    # lock onto the word inside some other command.
    PACK_CALL = {
        LIVE: 'mksquashfs "$LFS" "$SQUASHFS"',
        INSTALLER: 'mksquashfs "$LFS" "$ISO_ROOT/live.squashfs"',
    }

    # Where each stage's repair block ends: the line that starts its pack.
    REPAIR_END = {
        LIVE: 'echo "[INFO] Creating squashfs (compression:',
        INSTALLER: 'echo "[INFO] Creating squashfs..."',
    }

    # The two halves of the launcher the three files must agree on.
    RESOLVE_LOOP = 'for cand in /usr/bin/lightdm /usr/sbin/lightdm; do'
    LAUNCHER_TAIL = 'PIDFILE=/run/lightdm.pid'

    # Scaffolding the pack excludes, so the ownership sweep must leave it to
    # the build user: chowning it to root would break the running build for a
    # path that never rides into the image.
    SCAFFOLDING = ('sources', 'logs', 'cache', 'backups', 'live', 'image',
                   'tools', 'packages', 'lpm-repo', 'sysroot')

    @staticmethod
    def _code(content):
        """Drop comment lines so assertions only ever see real commands."""
        return '\n'.join(line for line in content.splitlines()
                         if not line.strip().startswith('#'))

    @classmethod
    def _pack_call(cls, script):
        """One stage's mksquashfs invocation, continuations included."""
        code = cls._code(script.read_text())
        lines = code[code.index(cls.PACK_CALL[script]):].splitlines()
        call = [lines[0]]
        for line in lines[1:]:
            call.append(line)
            if not line.rstrip().endswith('\\'):
                break
        return '\n'.join(call)

    @classmethod
    def _repair_block(cls, script):
        """The pack-time repair, exactly as shipped, heredoc included."""
        code = cls._code(script.read_text())
        start = code.index('BUILD_UID=$(id -u)')
        return code[start:code.index(cls.REPAIR_END[script], start)]

    # Where the pack-time PAM repair of each stage starts and stops.
    PAM_START = 'PAM_REFERENCED=""'

    @classmethod
    def _pam_block(cls, script):
        """The shipped PAM downgrade loop, from its first assignment to the pack."""
        code = cls._code(script.read_text())
        start = code.index(cls.PAM_START)
        return code[start:code.index(cls.REPAIR_END[script], start)]

    @classmethod
    def _launcher(cls, script, tag):
        """One shipped init-script here-document, from PIDFILE to esac."""
        text = script.read_text()
        body = text[text.index(f"<<'{tag}'"):]
        body = body[:body.index(f'\n{tag}\n')]
        return body[body.index(cls.LAUNCHER_TAIL):]

    def test_a_node_the_tree_cannot_hold_is_packed_as_a_pseudo_file(self):
        """An unprivileged stage can still ship a real node: -p needs no root.

        The on-disk repair is the preferred fix, but the cached tree's /dev is
        owned by another uid and the runner may have no sudo, so a node that
        cannot be created on disk has to be created in the archive.  Order is
        load-bearing and measured: a -p given after the -e list never reaches
        the archive at all (-e takes the rest of the command line as
        patterns), and a -p without the matching -e is ignored because the
        stale path still exists in the source tree.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert 'NODE_PSEUDO=()' in code and 'NODE_EXCLUDE=()' in code, \
                f'{script} has no pseudo-node fallback to fall back on'
            assert code.index('NODE_PSEUDO=()') \
                < code.index('while read -r node type major minor mode'), \
                f'{script} fills the arrays before declaring them'
            assert ('NODE_PSEUDO+=(-p "dev/$node $type $mode 0 0 $major '
                    '$minor")') in code, \
                f'{script} does not name the node it could not create on disk'
            assert 'NODE_EXCLUDE+=("dev/$node")' in code, \
                f'{script} packs a pseudo file over a path it never '\
                f'excludes, which mksquashfs answers by keeping the '\
                f'placeholder'
            assert ('$SUDO mknod -m "$mode" "$LFS/dev/$node" "$type" '
                    '"$major" "$minor" || true') in code, \
                f'{script} still lets a refused mknod abort the stage '\
                f'under `set -e`, the hostage the fallback exists to remove'
            call = self._pack_call(script)
            assert call.index('${NODE_PSEUDO[@]}') < call.index('-wildcards'), \
                f'{script} passes -p after the wildcard switch, where the '\
                f'-e list swallows it and the node vanishes from the image'
            assert call.index('-e ') < call.index('${NODE_EXCLUDE[@]}'), \
                f'{script} excludes the stale node outside the -e list'

    def test_the_pseudo_node_lands_in_the_archive(self, tmp_path):
        """Play the shipped loop on a dev/ that cannot be changed, and read it back.

        squashfs-tools 4.6.1, run as an ordinary user, over a tree whose dev/
        is 0555 and whose dev/null is a stale regular file: the archive must
        carry six character devices owned by root, and the control pack -- the
        same -p without the -e -- must still carry the placeholder.  The
        control is what makes the assertion mean something: without it a -p
        that mksquashfs silently ignored could not be told apart from one that
        worked.
        """
        if shutil.which('mksquashfs') is None or \
                shutil.which('unsquashfs') is None:
            pytest.skip('squashfs-tools not installed on this host')
        if os.geteuid() == 0:
            pytest.skip('the read-only dev/ premise needs a non-root run')
        code = self._code(self.LIVE.read_text())
        loop = ('NODE_PSEUDO=()\nNODE_EXCLUDE=()\n'
                + code.split('NODE_EXCLUDE=()\n', 1)[1]
                .split('\nNODES\n', 1)[0] + '\nNODES\n')
        lfs = tmp_path / 'lfs'
        (lfs / 'dev').mkdir(parents=True)
        (lfs / 'dev' / 'null').write_text('stale placeholder\n')
        (lfs / 'hello.txt').write_text('hello\n')
        os.chmod(lfs / 'dev', 0o555)

        def pack(dest, extra):
            wrapper = tmp_path / f'pack-{dest.stem}.sh'
            wrapper.write_text(
                'set -e\n'
                f'LFS="{lfs}"\nSUDO=""\n{loop}\n'
                f'mksquashfs "$LFS" "{dest}" -noappend "${{NODE_PSEUDO[@]}}" '
                f'-wildcards -e "hello.txt"{extra}\n')
            return subprocess.run(['bash', str(wrapper)],
                                  capture_output=True, text=True)

        archive = tmp_path / 'with.squashfs'
        done = pack(archive, ' "${NODE_EXCLUDE[@]}"')
        assert done.returncode == 0, \
            f'the fallback failed the stage instead of packing: {done.stderr}'
        nodes = {line.rsplit(' ', 1)[-1]: line
                 for line in self._listing(archive, 'dev')}
        for name in ('console', 'tty', 'null', 'zero', 'random', 'urandom'):
            key = f'squashfs-root/dev/{name}'
            assert key in nodes, f'{name} did not reach the archive: {nodes}'
            assert nodes[key].startswith('c'), \
                f'{key} is not a character device: {nodes[key]}'
            assert 'root/root' in nodes[key], \
                f'{key} is not owned by root: {nodes[key]}'
        null = nodes['squashfs-root/dev/null']
        assert re.search(r'\b1,\s*3\b', null), \
            f'dev/null does not carry its major/minor: {null}'

        control = tmp_path / 'without.squashfs'
        stale = pack(control, '')
        assert stale.returncode == 0, 'the control pack should not fail'
        lines = self._listing(control, 'dev')
        assert any('Pseudo file' in line for line in
                   (stale.stdout, stale.stderr)), \
            'mksquashfs stopped saying anything about the ignored pseudo file'
        assert not any(line.rsplit(' ', 1)[-1] == 'squashfs-root/dev/null'
                       and line.startswith('c') for line in lines), \
            'the -e list is not what makes the pseudo file win, so the '\
            'ordering this stage depends on is unproven'

    @staticmethod
    def _listing(archive, target):
        """`unsquashfs -ll` lines for one subtree of a packed archive."""
        done = subprocess.run(
            ['unsquashfs', '-no-progress', '-ll', str(archive), target],
            capture_output=True, text=True)
        return [line for line in done.stdout.splitlines()
                if line.startswith(('-', 'c', 'd', 'l', 's'))
                and 'squashfs-root/' in line]

    def test_the_cache_chown_is_repaired_at_pack_time(self):
        """Ownership the cache destroyed has to come back before the pack.

        The sweep is keyed on the build uid, so a tree built privileged is
        walked and left alone, and it prunes exactly what the pack excludes.
        Measured on 20261125 without it: 1100 uid-1002 files against 566
        root-owned ones under /usr/bin and /usr/sbin, /etc/passwd itself uid
        1002.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert 'BUILD_UID=$(id -u)' in code, \
                f'{script} no longer knows whose uid it is undoing'
            assert 'if [ "$BUILD_UID" != "0" ]; then' in code, \
                f'{script} sweeps a tree that was built as root for nothing'
            assert '-uid "$BUILD_UID" -exec chown -h 0:0' in code, \
                f'{script} does not key the reset on the build uid, or '\
                f'loses the symlink case with a dereferencing chown'
            assert '-xdev' in code, \
                f'{script} could follow a bind mount out of the rootfs'
            assert code.index('BUILD_UID=$(id -u)') \
                < code.index(self.PACK_CALL[script]), \
                f'{script} repairs after packing, which fixes nothing'

    def test_the_pack_and_the_iso_write_run_privileged(self):
        """The tree this stage packs was just chowned to root, for the image's sake.

        So the packer has to be able to read it and the ISO has to land somewhere
        the build user can write: `$SUDO' on both, and $LFS handed back after the
        archive is written, because builder.py still drops build_info.json and
        sbom.spdx.json there (builder.py writes them into output_dir) and the
        workflow's own `test -s' runs as the runner.  Measured on 20261129 without
        it: exit 32 from xorriso, no image, and 71 empty members among the
        107796 files of the squashfs that same stage had just written.
        """
        iso_var = {self.INSTALLER: '$INSTALLER_ISO', self.LIVE: '$ISO_OUT'}
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            pack_line = next(line for line in code.splitlines()
                             if self.PACK_CALL[script] in line)
            assert pack_line.strip().startswith('$SUDO mksquashfs'), \
                f'{script} packs a root-owned tree as the build user and '\
                f'calls that a success'
            assert code.count('xorriso -as mkisofs') == \
                code.count('$SUDO xorriso -as mkisofs'), \
                f'{script} still writes an ISO unprivileged in one boot mode'
            assert f'hand_back "{iso_var[script]}"' in code, \
                f'{script} leaves the ISO root-owned for the read-back gates, '\
                f'the workflow test -s and upload-artifact'
            assert 'hand_back "$SQUASHFS"' in code or \
                'hand_back "$ISO_ROOT/live.squashfs"' in code, \
                f'{script} leaves the squashfs unreadable to its own verifier'
            assert '$SUDO chown "$BUILD_UID:$BUILD_GID" "$LFS"' in code, \
                f'{script} never gives the tree directory back'
            # Order is the whole fix: reset, pack, hand the directory back, write.
            assert code.index('-uid "$BUILD_UID" -exec chown -h 0:0') \
                < code.index('$SUDO mksquashfs'), \
                f'{script} hands $LFS back before it is packed'
            assert code.index('$SUDO mksquashfs') \
                < code.index('$SUDO chown "$BUILD_UID:$BUILD_GID" "$LFS"') \
                < code.index('$SUDO xorriso -as mkisofs'), \
                f'{script} writes the ISO before packing, or hands the '\
                f'directory back after the pack and before the reset'

    def test_the_handback_cannot_abort_the_stage(self):
        """A helper that dies is worse than the ownership it failed to fix.

        Every stage runs under `set -e' (both files set -euo pipefail), so the
        handback has to be tolerant on both of its commands and a no-op for a
        build that was already privileged.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert 'BUILD_GID=$(id -g)' in code, f'{script} chowns to uid:'
            start = code.index('hand_back() {')
            helper = code[start:code.index('\n}\n', start)]
            assert '[ "$BUILD_UID" != "0" ] || return 0' in helper, \
                f'{script} runs a root handback as root for nothing'
            assert 'echo "[WARN] could not hand back' in helper, \
                f'{script} fails silently when a product stays out of reach'
            assert '$SUDO chmod a+r "$@" 2>/dev/null || true' in helper, \
                f'{script} lets a refused chmod abort the stage'
            assert 'exit 1' not in helper

    def test_an_unprivileged_pack_hollows_what_it_cannot_read(self, tmp_path):
        """The premise for `$SUDO mksquashfs', measured rather than asserted.

        squashfs-tools reports an unreadable member and exits 0, so a stage that
        trusts the exit status ships a rootfs whose /etc/shadow is 0 bytes.  If a
        future version starts failing instead, this test says so and the stage
        can go back to trusting the status.
        """
        if shutil.which('mksquashfs') is None or \
                shutil.which('unsquashfs') is None:
            pytest.skip('squashfs-tools not installed on this host')
        if os.geteuid() == 0:
            pytest.skip('root reads a 0000 file, so the premise needs a '
                        'non-root run')
        tree = tmp_path / 'tree'
        (tree / 'usr' / 'sbin').mkdir(parents=True)
        for member in (tree / 'etc_shadow', tree / 'usr' / 'sbin' / 'mount.nfs'):
            member.write_text('the bytes the image needs\n')
            os.chmod(member, 0o000)
        archive = tmp_path / 'hollow.squashfs'
        done = subprocess.run(
            ['mksquashfs', str(tree), str(archive), '-comp', 'xz', '-noappend'],
            capture_output=True, text=True)
        if done.returncode != 0:
            pytest.skip(f'the installed squashfs-tools fails outright, so the '
                        f'hollowing premise no longer holds: {done.stderr}')
        # mksquashfs reports the unreadable members on stderr, not stdout
        # (measured here); counting only one stream would pass on an archive
        # that shipped hollow.
        assert (done.stdout + done.stderr).count('Failed to read file') == 2, \
            done.stdout + done.stderr
        for name in ('etc_shadow', 'usr/sbin/mount.nfs'):
            content = subprocess.run(
                ['unsquashfs', '-no-progress', '-cat', str(archive), name],
                capture_output=True, text=True)
            assert content.stdout == '', \
                f'{name} still reached the archive with its content, so the '\
                f'privilege this stage asks for is unexplained'

    def test_a_read_only_parent_costs_the_iso_write(self, tmp_path):
        """The other half of the premise, and the mutation proof for the handback.

        Measured on this tree with the real exit code the stage reported: writing
        into a directory the caller cannot write is not a warning for xorriso, it
        is exit 32 with `Failed to open device (a pseudo-drive) : Permission
        denied' - and 32 is exactly what `Stage failed: installer (exit code: 32)'
        carried into the nightly log.  The same command succeeds the moment the
        directory is writable again, which is what handing $LFS back restores.
        """
        if shutil.which('xorriso') is None:
            pytest.skip('xorriso not installed on this host')
        if os.geteuid() == 0:
            pytest.skip('CAP_DAC_OVERRIDE makes a 0555 parent writable for root')
        src = tmp_path / 'iso-root'
        src.mkdir()
        (src / 'index.html').write_text('boot payload\n')
        parent = tmp_path / 'lfs'
        parent.mkdir()
        iso = parent / 'x.iso'
        os.chmod(parent, 0o555)
        try:
            blocked = subprocess.run(
                ['xorriso', '-as', 'mkisofs', '-o', str(iso), str(src)],
                capture_output=True, text=True)
            assert blocked.returncode == 32, \
                f'xorriso changed its failure mode: {blocked.returncode}'
            assert 'Permission denied' in blocked.stderr, blocked.stderr
            assert 'Failed to open device (a pseudo-drive)' in blocked.stderr
            os.chmod(parent, 0o755)
            written = subprocess.run(
                ['xorriso', '-as', 'mkisofs', '-o', str(iso), str(src)],
                capture_output=True, text=True)
            assert written.returncode == 0, written.stderr
            assert iso.stat().st_size > 32768, iso.stat()
        finally:
            os.chmod(parent, 0o755)

    def test_the_setuid_sweep_names_the_programs_the_image_needs(self):
        """chown clears S_ISUID, and four of those programs are the login path.

        su, passwd and unix_chkpwd (the book installs it `chmod -v 4755`) for
        any authentication, pkexec for the `pkexec calamares` launcher blfs/22
        wires -- sudo is not in the image, so pkexec is the only route to the
        installer.  Xorg stays off the list on purpose: the display manager
        already starts it as root, so making it setuid only widens the surface.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            for path in ('usr/bin/passwd=4755', 'usr/bin/su=4755',
                         'usr/bin/pkexec=4755', 'usr/sbin/unix_chkpwd=4755',
                         'usr/bin/sudo=4755'):
                assert path in code, \
                    f'{script} no longer restores {path.split("=")[0]}'
            assert 'usr/bin/Xorg=' not in code, \
                f'{script} makes Xorg setuid, which the DM already runs as root'
            assert '[ -e "$LFS/$path" ] || continue' in code, \
                f'{script} dies on a profile that does not ship the package'
            assert '$SUDO chmod "$mode" "$LFS/$path" 2>/dev/null || true' \
                in code, \
                f'{script} lets a refused chmod abort the stage under `set -e`'

    def test_the_sweep_leaves_the_build_scaffolding_alone(self):
        """What the pack excludes must stay the build user's to write in.

        The prune list and the mksquashfs exclude list are the same set on
        purpose; dev/ is pruned too, because the node loop above owns it and a
        chown there would be applied to a live bind mount on the unmounted
        path.  The accounts get their homes back from the image's own passwd
        afterwards, which is why /home is not on the prune list.
        """
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            call = self._pack_call(script)
            for name in self.SCAFFOLDING:
                assert f'-path "$LFS/{name}"' in code, \
                    f'{script} chowns {name}/, which the build still writes to'
                assert f'"{name}/*"' in call, \
                    f'{script} excludes {name}/ from the image without '\
                    f'pruning it out of the sweep'
            assert '-path "$LFS/dev"' in code, \
                f'{script} sweeps the /dev the node loop just built'
            assert '$SUDO chown -R "$huid:$hgid" "$LFS$hdir"' in code, \
                f'{script} hands every account home to root'
            assert "awk -F: '$3 >= 1000" in code, \
                f'{script} no longer reads the homes back from the image passwd'
            assert 'var/lib/lightdm' in code and 'var/cache/lightdm' in code, \
                f'{script} leaves the greeter state owned by the build uid'

    def test_the_repair_cannot_abort_the_pack(self, tmp_path):
        """Run the shipped block against a tree it cannot fully fix.

        A repair that dies is worse than the bug it repairs: the stage would
        produce no image at all.  This plays it with SUDO empty over a tree
        with no sudo, no setuid privileges and a launcher that must come back,
        and requires the block to reach its end (bash is run with -e, like the
        runner does).
        """
        for script in (self.INSTALLER, self.LIVE):
            lfs = tmp_path / script.stem / 'lfs'
            (lfs / 'etc' / 'init.d').mkdir(parents=True)
            (lfs / 'usr' / 'bin').mkdir(parents=True)
            (lfs / 'home' / 'live').mkdir(parents=True)
            (lfs / 'var' / 'lib' / 'lightdm').mkdir(parents=True)
            (lfs / 'etc' / 'passwd').write_text(
                'live:x:1000:1000::/home/live:/bin/bash\n'
                'lightdm:x:109:116::/var/lib/lightdm:/sbin/nologin\n')
            daemon = lfs / 'usr' / 'bin' / 'lightdm'
            daemon.write_text('#!/bin/sh\n')
            daemon.chmod(0o755)
            launcher = lfs / 'etc' / 'init.d' / 'lightdm'
            launcher.write_text('#!/bin/sh\nDAEMON=/usr/sbin/lightdm\n'
                                'start-stop-daemon -S -b -m -p "$PIDFILE" '
                                '-x "$DAEMON"\n')
            wrapper = tmp_path / f'{script.stem}-repair.sh'
            wrapper.write_text('set -e\n'
                               f'LFS="{lfs}"\nSUDO=""\n'
                               + self._repair_block(script) +
                               '\necho REPAIR-REACHED-THE-PACK\n')
            done = subprocess.run(['bash', str(wrapper)],
                                  capture_output=True, text=True)
            assert done.returncode == 0, \
                f'{script} aborted at its own repair: {done.stderr}'
            assert 'REPAIR-REACHED-THE-PACK' in done.stdout, \
                f'{script} never returned from the repair block'
            text = launcher.read_text()
            assert 'start-stop-daemon' not in text or \
                'Could not rewrite' in done.stdout, \
                f'{script} rewrote the launcher and reported a failure, or '\
                f'left a launcher that cannot run and said nothing'

    def test_the_lightdm_launcher_needs_no_dpkg_tool(self):
        """start-stop-daemon is not on an LFS system, and /usr/sbin/lightdm is not either.

        The launcher resolves the daemon at run time, so a package built with
        another prefix still starts, and it refuses loudly when no daemon
        exists at all instead of failing inside a tool the rootfs never had.
        """
        dm = self._code(self.DM_STAGE.read_text())
        assert 'start-stop-daemon' not in dm, \
            'blfs/08d went back to the dpkg tool no LFS system ships'
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert self.RESOLVE_LOOP in code, \
                f'{script} no longer resolves the lightdm binary'
            # The repair may only rewrite a launcher that is actually broken,
            # and only when there is a daemon to point it at.
            assert 'grep -q start-stop-daemon "$LIGHTDM_INIT"' in code, \
                f'{script} would overwrite a launcher it did not need to fix'
            assert 'if [ -n "$LIGHTDM_BIN" ] && [ -f "$LIGHTDM_INIT" ]' in code, \
                f'{script} rewrites the launcher of a tree with no daemon'
            assert 'Could not rewrite $LIGHTDM_INIT' in code, \
                f'{script} has no honest warning for a launcher it cannot fix'

    def test_the_three_launchers_are_the_same_launcher(self):
        """08d is the source of truth, the final stages repair its cached copy.

        blfs/08d runs before the resume point, so a cached build keeps the file
        the cache shipped.  The two paths may not drift: an image whose
        launcher differs from the one the stage writes is an image nobody
        tested.  Compared from PIDFILE to esac, which is the behaviour.
        """
        reference = self._launcher(self.DM_STAGE, 'SYSV')
        assert self.LAUNCHER_TAIL in reference
        for script, tag in ((self.LIVE, 'LDMINIT'),
                            (self.INSTALLER, 'LDMINIT')):
            shipped = self._launcher(script, tag)
            assert shipped == reference, \
                f'{script} repaired launcher differs from blfs/08d:\n' \
                f'{shipped[:200]}\n---\n{reference[:200]}'

    def test_a_cached_greeter_conf_is_repinned_after_the_resume_point(self):
        """blfs/30 runs on both the cold and the cached path; 08d does not.

        The cached image carried the xfce configuration beside the five
        lg3d.xsessions entries -- mtime 12:51 against 22:21, the two sides of
        the resume point.  The rewrite is the same content 08d writes for an
        xorg_only profile, so cold and cached builds converge, and a failure
        warns instead of dying.
        """
        content = self.LG3D_STAGE.read_text()
        gate = ('if [ "$DM_OWNS_DISPLAY" = "true" ]; then\n'
                '    run_privileged mkdir -p "$LFS/etc/lightdm"')
        assert gate in content, \
            'blfs/30 no longer rewrites the greeter configuration'
        block = content[content.index(gate):]
        block = block[:block.index('\nfi\n')]
        assert 'user-session=lg3d-${LG3D_MODE}' in block, \
            'the rewritten conf must name the session the profile selected'
        assert 'greeter-session=lightdm-gtk-greeter' in block
        assert 'session-wrapper' not in block, \
            'the rewritten conf would hand LightDM a startxfce4 that is absent'
        assert 'autologin' not in block, \
            'the rewritten conf autologins past the mode picker'
        assert 'Could not write $LFS/etc/lightdm/lightdm.conf' in block, \
            'a conf it cannot write has to warn, not cost the image'
        # Same keys 08d writes for an xorg_only profile, so the pair is
        # idempotent whichever path the build took.
        dm = self.DM_STAGE.read_text()
        guard = dm.index('if [ "${LG3D_GREETER:-false}" = "true" ]; then')
        branch = dm[guard:dm.index('\nelse\n', guard)]
        for key in ('greeter-session=lightdm-gtk-greeter',
                    'run-directory=/run/lightdm'):
            assert key in branch and key in block, \
                f'the two lightdm.conf writers no longer agree on {key}'

    def test_the_live_account_can_authenticate_at_the_greeter(self):
        """No /etc/shadow, a blank live password, and pam_unix without nullok.

        pam_unix(8) does not permit a blank official password unless the rule
        says `nullok`, and no PAM file in this repository says it, so the
        passwordless account blfs/30 creates could not log in even once the
        greeter was up.  The exemption is scoped to that one account and every
        other user still falls through to system-auth; blfs/22 deletes `live`
        on the installed target, which leaves the rule inert there.
        """
        content = self.LG3D_STAGE.read_text()
        gate = 'if [ "$LIVE_SYSTEM" = "true" ] && '\
               '[ "$DM_OWNS_DISPLAY" = "true" ]; then'
        assert gate in content, \
            'blfs/30 no longer scopes the live authentication fix'
        block = content[content.index(gate):]
        block = block[:block.index('\nfi\n')]
        assert '[success=done default=ignore] pam_succeed_if.so user = live' \
            in block, 'the live account still has no way past pam_unix'
        for line in ('auth        include     system-auth',
                     'account     include     system-auth',
                     'password    include     system-auth',
                     'session     include     system-auth'):
            assert line in block, \
                f'the rewritten PAM file drops {line!r}, which blfs/08d ships'
            assert line in content, \
                'blfs/30 must stay a superset of blfs/08d /etc/pam.d/lightdm'
        assert 'Could not write $LFS/etc/pam.d/lightdm' in block, \
            'a PAM file it cannot write has to warn, not cost the image'

    def test_no_probe_discards_output_through_an_unmounted_dev(self):
        """`>/dev/null` in a chroot command string is how /dev/null was born.

        The stage runs inside the chroot, so the redirect is resolved against
        the tree being packed, not the host: bash creates a regular file in an
        empty dev/ and the probe still returns the status it was asked for.  A
        stage that bind-mounts /dev first is safe, so the guard allows it there
        and forbids it everywhere else.  blfs/28 mounts nothing, which is why
        its two probes now read their status instead of throwing stdout away.
        """
        inner = re.compile(r'-c\s+"[^"]*/dev/null')
        offenders = []
        for directory in self.STAGE_DIRS:
            for script in sorted(directory.glob('*.sh')):
                text = script.read_text()
                lines = [line for line in self._code(text).splitlines()
                         if inner.search(line)]
                if lines and 'mount --bind /dev' not in text:
                    offenders.append(script)
        assert not offenders, \
            f'{offenders}: a chroot probe writing to /dev/null in a tree '\
            f'with no /dev mounts a regular file where the image needs a '\
            f'device'
        knowledge = self._code(self.KNOWLEDGE_STAGE.read_text())
        assert not re.search(r"run_chroot '[^']*/dev/", knowledge), \
            'blfs/28 chroots a command that touches /dev and never mounts it'
        assert "run_chroot 'getent group ollama'" in knowledge
        assert "run_chroot 'getent passwd ollama'" in knowledge

    def test_a_rule_naming_a_missing_pam_module_is_downgraded(self, tmp_path):
        """`session required pam_selinux.so' with no module is a refused login.

        Linux-PAM turns a dlopen failure inside a `required' or `requisite' rule
        into PAM_MODULE_UNKNOWN and fails the whole stack -- the greeter
        authenticates and then cannot open the session.  Measured on
        lg3d-nightly-20261125: /etc/pam.d references 14 modules and two are
        absent from the image, pam_selinux.so twice as `session required' in
        system-auth (which /etc/pam.d/lightdm pulls with `session include
        system-auth') and pam_pwquality.so as `password requisite' in
        system-password.  The shipped block runs here over a synthetic tree: the
        dangling module must come back optional, the installed one untouched,
        use_authtok dropped with it, and the block must return under
        `set -euo pipefail', the shell both packing stages run in.
        """
        for script in (self.INSTALLER, self.LIVE):
            lfs = tmp_path / script.stem / 'lfs'
            pamd = lfs / 'etc' / 'pam.d'
            mods = lfs / 'usr' / 'lib' / 'security'
            pamd.mkdir(parents=True)
            mods.mkdir(parents=True)
            (pamd / 'system-auth').write_text(
                'auth     required  pam_unix.so\n'
                'session  required  pam_selinux.so close\n'
                'session  required  pam_selinux.so open\n')
            (pamd / 'system-password').write_text(
                'password requisite pam_pwquality.so retry=3\n'
                'password required  pam_unix.so sha512 shadow '
                'use_authtok rounds=65536\n')
            (mods / 'pam_unix.so').write_text('a fixture, not an elf\n')
            wrapper = tmp_path / f'{script.stem}-pam.sh'
            wrapper.write_text('set -euo pipefail\n'
                               f'LFS="{lfs}"\nSUDO=""\n'
                               + self._pam_block(script) +
                               '\necho PAM-REPAIR-DONE\n')
            done = subprocess.run(['bash', str(wrapper)],
                                  capture_output=True, text=True)
            assert done.returncode == 0, \
                f'{script} aborted at its own PAM repair: {done.stderr}'
            assert 'PAM-REPAIR-DONE' in done.stdout, \
                f'{script} never returned from the PAM repair'
            auth = (pamd / 'system-auth').read_text()
            assert 'session  required  pam_selinux.so' not in auth, \
                f'{script} left a required rule naming a module that is not there'
            assert auth.count('session  optional  pam_selinux.so') == 2, \
                f'both rules must come back optional: {auth}'
            assert 'auth     required  pam_unix.so' in auth, \
                f'{script} rewrote a rule for a module the tree ships'
            pw = (pamd / 'system-password').read_text()
            assert 'password optional pam_pwquality.so retry=3' in pw, \
                f'{script} left the password stack gated on a missing module'
            assert 'use_authtok' not in pw, \
                'pam_unix refuses with no token stored by an earlier module, '\
                'so a login that works would still break passwd'
            assert 'sha512' in pw and 'rounds=65536' in pw, \
                'only the keyword and the flag that depended on it may change'
            for named in ('pam_selinux.so', 'pam_pwquality.so'):
                assert f'needs {named}' in done.stdout, \
                    f'{script} hid the gap it repaired: {named}'
            assert 'needs pam_unix.so' not in done.stdout, \
                f'{script} warned about a module the tree does ship'

    def test_both_pack_stages_carry_the_same_pam_repair(self):
        """Whichever stage packs the rootfs has to repair it the same way.

        final/15 builds the live media and final/14 the installer image, and a
        profile takes one path or the other; two repairs that drift mean an
        image nobody measured.  Compared as shipped code, comments dropped, and
        both must sit before their mksquashfs call -- after it the bytes are
        frozen and a repair only changes the next build.
        """
        installer = self._pam_block(self.INSTALLER)
        assert installer == self._pam_block(self.LIVE), \
            f'the two pack-time PAM repairs no longer match:\n'\
            f'{installer[:200]}\n---\n{self._pam_block(self.LIVE)[:200]}'
        for script in (self.INSTALLER, self.LIVE):
            code = self._code(script.read_text())
            assert code.index(self.PAM_START) < code.index(self.PACK_CALL[script]), \
                f'{script} repairs the PAM stacks after packing the image'

    def test_the_session_finds_a_jvm_on_its_path(self):
        """run-lg3d.sh probes four places for a JDK and the image answered none.

        Read out of lg3d-nightly-20261125, the probe order is an inherited
        JAVA_HOME, /home/fedora/.jdks/jdk-21.0.12.1+1, the macOS
        /usr/libexec/java_home, then `command -v java'.  All four are dead ends
        in that listing (/home/fedora 0 hits, /usr/libexec/java_home 0 hits),
        and a display-manager session runs the chosen .desktop Exec with the
        greeter's environment rather than a login shell, so /etc/profile.d/
        java.sh -- the only thing exporting JAVA_HOME here -- never runs either.
        The session died on "ERROR: no JDK 21 found" before gradle was ever
        reached, while /usr/lib/java/jdk/bin/java sat in the image root/root
        0755.  One pair of symlinks on the default PATH resolves the fourth
        probe, and it is guarded because a profile without java-dev has no JDK.
        """
        content = self.LG3D_STAGE.read_text()
        gate = 'if [ -x /usr/lib/java/jdk/bin/java ]; then'
        assert gate in content, \
            'blfs/30 no longer puts a JVM on the session PATH'
        block = content[content.index(gate):]
        block = block[:block.index('\nfi\n')]
        assert 'ln -sf /usr/lib/java/jdk/bin/java /usr/bin/java' in block, \
            'the fourth probe of run-lg3d.sh needs java on PATH'
        assert 'ln -sf /usr/lib/java/jdk/bin/javac /usr/bin/javac' in block, \
            'lg3d compiles against javac, not a jre'
        assert 'no JVM on PATH' in block and 'log_warning' in block, \
            'a JDK-less tree has to say so and keep building, not abort'

    def test_the_session_can_build_in_the_lg3d_tree(self):
        """./gradlew writes .gradle/ and build/ under a tree that was 0755 root.

        Measured in the same listing: /opt/lg3d drwxr-xr-x root/root and
        lg3d-core drwxrwxr-x root/root -- group root, which the live account
        (uid/gid 1001) is not in -- with no directory under it writable by
        other.  Nothing can be run in place instead: the image holds no compiled
        output, only the 90 files of lg3d-core/build-tools/ that come from the
        source archive.  The tree goes to wheel, the group create_live_user
        gives `live' and blfs/22's users.conf gives the first installed user,
        with setgid on the directories so whatever the launch builds inherits
        it.  World-writable was rejected on purpose: this is a tree every user
        runs from.
        """
        content = self.LG3D_STAGE.read_text()
        gate = 'if getent group wheel >/dev/null; then'
        assert gate in content, \
            'blfs/30 no longer hands /opt/lg3d to the admin group'
        block = content[content.index(gate):]
        block = block[:block.index('\nfi\n')]
        assert 'chgrp -R wheel /opt/lg3d ||\n        log_warning' in block, \
            'an unguarded chgrp aborts the chroot script under `set -e'\
            ' the moment the group is missing'
        assert 'chmod -R g+w /opt/lg3d || true' in block
        assert "find /opt/lg3d -type d -exec chmod g+s {} + || true" in block, \
            'without setgid, what the build creates stops being writable'
        assert 'chmod -R o+w' not in block and 'chmod -R 0777' not in block, \
            'the tree went world-writable to fix one account'
        assert 'no wheel group in the image' in block, \
            'the case this cannot fix has to be reported, not silent'

    def test_selinux_does_not_enforce_an_unlabeled_image(self):
        """A policy with nothing to label the tree with denies every path.

        Measured on lg3d-nightly-20261125: config/kernel-config carries
        CONFIG_SECURITY_SELINUX=y, /etc/selinux/config says SELINUX=enforcing,
        rcS.d/S02selinux runs selinux-firstboot -- and the image ships no
        file_contexts database at that path (only file_contexts.subs_dist and
        media), while `unsquashfs -s' reports "Number of xattr ids 0", so not
        one file in the packed rootfs carries a label.  Loading a policy over
        that makes everything unlabeled_t and an enforcing kernel denies init,
        the display manager and PAM itself.  The stage now recovers the compiled
        database from the refpolicy build tree before deleting it, writes
        permissive when it is still missing, and skips the policy load on live
        media, where the read-only lower layer can never be relabeled.  final/16
        reports the mode as a compliance gap (WARN, not FAIL), so none of this
        can cost the ISO.
        """
        content = self.SELINUX_STAGE.read_text()
        assert 'SELINUX_EFFECTIVE="$SELINUX_MODE"' in content
        assert 'SELINUX=${SELINUX_EFFECTIVE}' in content, \
            'the config has to be written from the resolved mode'
        assert 'SELINUX=${SELINUX_MODE}' not in content, \
            'the config went back to promising an enforcing boot it cannot deliver'
        assert 'SELINUX_EFFECTIVE=permissive' in content, \
            'a missing labeling database must downgrade the mode, not ship it'
        assert 'contexts/files" 2>/dev/null &&' in content, \
            'the file_contexts recovery died with its install chain unguarded'
        assert 'log_warning "found $fc but could not install it as file_contexts"' \
            in content, 'a database it found but could not place has to be reported'
        fc = content.index('for fc in build/"${SELINUX_TYPE:-targeted}"')
        assert fc < content.index('popd >/dev/null; rm -rf "$dir"', fc), \
            'the build tree is deleted before the database is read out of it'
        live = content.index('if [ -d /.live ]; then')
        assert live < content.index('load_policy -i', live), \
            'live media still loads a policy over an unlabeled squashfs'
        assert live < content.index('fixfiles -F relabel', live), \
            'the live branch would copy the whole tree into the overlay'
        assert 'Number of xattr ids 0' in content, \
            'the measurement that justifies the live skip belongs beside it'
        assert 'make -C pam PREFIX=/usr LIBDIR=/usr/lib' in content, \
            'libselinux builds pam_selinux on its own; the stage stopped asking'
        assert 'if install -m 0755 pam/pam_selinux.so /usr/lib/security/ '\
            '2>/dev/null; then' in content, \
            'an install that cannot write has to warn, not abort the stage'
        append = content.index(
            'if [ -f /usr/lib/security/pam_selinux.so ] || '
            '[ -f /lib/security/pam_selinux.so ]; then')
        assert append < content.index(
            'echo "session  required  pam_selinux.so  close"'), \
            'the required rules went back to being written unconditionally'

    def test_system_password_names_only_modules_the_image_ships(self):
        """`password requisite pam_pwquality.so' with no libpwquality behind it.

        libpwquality-1.4.5.tar.bz2 is in packages/sources.list and no stage
        builds it, so pam_pwquality.so appears 0 times among the 125641 entries
        of the published image while system-password demanded it as requisite:
        every password change -- including the one blfs/17 asks for on first
        boot -- died with PAM_MODULE_UNKNOWN before pam_unix was reached.  The
        fallback keeps sha512 and the rounds and drops use_authtok, which
        pam_unix only accepts once a module before it stored a token, and the
        stage says out loud that quality is not enforced.  The gate runs
        host-side against $LFS, and /etc/security/pwquality.conf is still
        written, so the day libpwquality gets built is a flag change away.
        """
        content = self.HARDENING_STAGE.read_text()
        gate = 'if [ -e "$LFS/usr/lib/security/pam_pwquality.so" ] ||'
        assert gate in content, \
            'blfs/15 went back to requiring a module no stage installs'
        head = content[content.index(gate):]
        head = head[:head.index('\nfi\n')]
        assert head.count("<<'PAMPW'") == 2, \
            'the stack must be written by exactly one of the two branches'
        assert 'PASSWORD_QUALITY=enforced' in head
        assert 'PASSWORD_QUALITY="not enforced (module absent)"' in head, \
            'the fallback has to be recorded, not just warned once'
        fallback = head[head.rindex("<<'PAMPW'"):]
        assert 'pam_pwquality.so' not in fallback, \
            'the fallback still names the module that broke passwd'
        assert 'use_authtok' not in fallback, \
            'pam_unix with use_authtok and no stored token refuses the change'
        assert 'sha512' in fallback and 'rounds=65536' in fallback, \
            'the fallback lost the hashing policy it was meant to keep'
        assert 'pwquality ${PASSWORD_QUALITY}' in content, \
            'the stage summary claims a control it may not have applied'
