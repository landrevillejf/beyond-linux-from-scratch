import re
import subprocess
from pathlib import Path

import pytest


def test_release_workflow_restores_lfs_ownership_after_cache_copy():
    workflow = Path(".github/workflows/release.yml").read_text()
    copy_command = "sudo cp -v /tmp/lfs-sources/* /tmp/lfs-build/build-release/sources/ 2>/dev/null || true"
    chown_command = "sudo chown -R lfs:lfs /tmp/lfs-build/build-release"

    assert copy_command in workflow
    assert chown_command in workflow
    assert workflow.index(copy_command) < workflow.index(chown_command)


def test_relocate_step_chowns_scratch_dirs_to_runner():
    """The 'Relocate build scratch off /tmp tmpfs' step creates the scratch
    dirs with ``sudo mkdir``, leaving them root-owned.  The next step restores
    the package cache with an *unprivileged* ``tar -xz -C /tmp/`` into
    /tmp/lfs-sources; against a root-owned target that dies with
    'Permission denied' on every file, tar exits 2, and because the step is
    ``continue-on-error`` the run silently degrades to a cache MISS and
    re-downloads every source (lg3d Nightly #52).  Every workflow that
    relocates the scratch dirs must hand them to the runner before binding.
    """
    mkdir_glob = 'sudo mkdir -p "/mnt/lfs-scratch/$d" "/tmp/$d"'
    chown_glob = 'sudo chown "$(id -u):$(id -g)" "/mnt/lfs-scratch/$d" "/tmp/$d"'
    mount_glob = 'sudo mount --bind "/mnt/lfs-scratch/$d" "/tmp/$d"'
    checked = 0
    for wf in sorted(Path(".github/workflows").glob("*.yml")):
        text = wf.read_text()
        n_mkdir = text.count(mkdir_glob)
        if not n_mkdir:
            continue
        checked += 1
        assert text.count(chown_glob) == n_mkdir, (
            f"{wf.name}: relocate loop creates root-owned scratch dirs "
            f"({n_mkdir}x) without a matching runner chown "
            f"({text.count(chown_glob)}x); the unprivileged cache restore "
            f"will hit 'Permission denied'"
        )
        # The chown must precede the bind mount so the mountpoint is
        # runner-owned before any unprivileged write.
        assert text.index(chown_glob) < text.index(mount_glob), (
            f"{wf.name}: scratch chown must run before the bind mount"
        )
    assert checked >= 15, (
        f"expected the relocate step in >=15 workflows, found {checked}"
    )


def test_release_workflow_ensures_lfs_owns_build_dir_before_builder_runs():
    """Verify a full-tree chown is run immediately before builder.py.

    The root cause of the v0.52.14 release-job failure was a PermissionError
    when ``sudo -u lfs python3 builder.py`` tried to create its log directory
    inside ``/tmp/lfs-build/build-release/``.  Directories created by earlier
    steps with ``sudo mkdir`` are root-owned; the per-step ``chown`` scoped to
    ``build-release/`` is not sufficient when the cache is absent or a future
    step leaves root-owned content elsewhere in the tree.

    This test asserts that a defensive ``sudo chown -R lfs:lfs /tmp/lfs-build``
    (covering the whole build tree) is present in the workflow AND is ordered
    AFTER the test step but BEFORE the builder invocation.
    """
    workflow = Path(".github/workflows/release.yml").read_text()

    run_tests_cmd = "python3 -m pytest tests/"
    full_chown_cmd = "sudo chown -R lfs:lfs /tmp/lfs-build"
    build_cmd = "sudo -u lfs python3 builder.py"

    assert run_tests_cmd in workflow, "Run-tests step not found in release workflow"
    assert full_chown_cmd in workflow, (
        "Missing 'sudo chown -R lfs:lfs /tmp/lfs-build' step in release workflow"
    )
    assert build_cmd in workflow, "builder.py invocation not found in release workflow"

    # The *last* occurrence of the full-tree chown must appear after the test
    # runner step and before the builder.py invocation, ensuring lfs owns the
    # entire /tmp/lfs-build tree at the moment builder.py starts.
    last_chown_pos = workflow.rfind(full_chown_cmd)
    tests_pos = workflow.index(run_tests_cmd)
    build_pos = workflow.index(build_cmd)

    assert tests_pos < last_chown_pos, (
        "Full-tree chown must appear after the test step to guard against any "
        "root-owned content created during test collection or coverage reporting"
    )
    assert last_chown_pos < build_pos, (
        "Full-tree chown must appear before the builder.py invocation so that "
        "the lfs user can create its log directory without a PermissionError"
    )


class TestReleasePipelineHardening:
    """Guardrails for signing, compat pointers and 2 GB asset splitting."""

    # Both matrices publish through a create-release job that used to
    # require every leg to succeed.
    RELEASE_WORKFLOWS = ("nightly.yml", "weekly-full.yml", "looking-glass.yml")

    def _read(self, name):
        return Path(f".github/workflows/{name}").read_text()

    def _create_release(self, name):
        """Slice out the create-release job of a matrix workflow."""
        return self._read(name).split("create-release:")[1]

    def test_nightly_signing_step_is_secret_guarded(self):
        workflow = self._read("nightly.yml")
        assert "HAVE_GPG_KEY: ${{ secrets.GPG_PRIVATE_KEY != '' }}" in workflow
        assert "if: env.HAVE_GPG_KEY == 'true'" in workflow
        assert "gpg --batch --import" in workflow
        assert "--detach-sign --armor" in workflow

    def test_nightly_publishes_compat_iso_pointer(self):
        workflow = self._read("nightly.yml")
        assert "lfs-installer.iso.pointer" in workflow
        build_section = workflow.split("create-release:")[0]
        assert "iso_name=$ISO" in build_section
        assert "sha256=$SHA" in build_section

    def test_nightly_exports_split_rootfs_for_selected_profiles(self):
        workflow = self._read("nightly.yml")
        # Rootfs is only useful (and heavy) for the reference desktop and
        # the ARM target; other profiles must not pay the asset cost.
        assert "if: matrix.profile == 'xfce' || matrix.profile == 'arm64'" \
            in workflow
        assert "split -b 1900m" in workflow
        assert "rootfs-*.tar.zst.part-*" in workflow

    def test_nightly_prunes_old_releases(self):
        workflow = self._read("nightly.yml")
        create_release = workflow.split("create-release:")[1]
        assert "30 days ago" in create_release
        assert "gh release delete" in create_release

    def test_release_jobs_survive_a_partially_failed_matrix(self):
        """`needs.build-profiles.result` is the aggregate over the matrix,
        so it is `failure` as soon as one leg fails.  Nightly #230 built
        arm64, minimal/sysvinit, minimal/systemd and server successfully,
        uploaded their artifacts, and published nothing because the
        release job required every leg to pass.

        The aggregate is also `cancelled` when one leg loses the job budget,
        and lg3d nightly #102 measured that excluding it publishes nothing
        either -- while an upload step written `if: always()` does run in
        exactly that case (proof run 42365844687 job E shipped its artifact
        from a job killed by its own timeout), so a cancelled aggregate can
        hold a finished ISO.  Nothing here decides "worthless": the artifact
        probe inside each create-release job is what keeps an empty release
        from being created (test_release_jobs_are_skipped_when_nothing_was_built).
        """
        for name in self.RELEASE_WORKFLOWS:
            release = self._create_release(name)
            assert "if: always()" in release, name
            assert "needs.build-profiles.result != 'cancelled'" not in release, \
                f'{name} still throws away artifacts uploaded by a cancelled leg'
            # Re-introducing the all-or-nothing gate anywhere in either
            # workflow reproduces the same silent loss.
            assert "needs.build-profiles.result == 'success'" \
                not in self._read(name), name

    def test_release_upload_runs_before_the_boot_gate(self):
        """An ISO a leg finished must be handed over whatever the gate says.

        Nightly #102 is the measurement: the leg wrote its 1.4 GB ISO, the
        smoke step failed, and the upload -- behind the gate, on the implicit
        success() -- was skipped, so no release existed for that night at all.

        The guard must be the unconditional `if: always()', not
        `!cancelled()': proof run 42365666492 job D showed the latter is
        false on a job killed by its budget, i.e. the sysvinit leg of #102
        would still have shipped nothing.
        """
        for name in ("nightly.yml", "weekly-full.yml", "looking-glass.yml"):
            wf = self._read(name)
            upload = wf.index('- name: Upload release artifacts')
            smoke = wf.find('- name: Boot artifact in QEMU')
            if smoke != -1:
                assert upload < smoke, \
                    f'{name} lets the boot gate decide whether the ISO ships'
            step = wf[upload:].split('\n      - name:', 1)[0]
            assert 'if: always()' in step, \
                f'{name} uploads only on a leg where every earlier step passed'
            assert "if: '!cancelled()'" not in step, \
                f'{name} uploads nothing when the leg loses its time budget'

    def test_release_jobs_keep_failure_logs_off_the_release(self):
        """Failed legs upload release-logs-* archives; with the gate
        relaxed they now coexist with successful legs, so the download has
        to be scoped or ~4 MB of failure logs per profile become release
        assets."""
        for name in self.RELEASE_WORKFLOWS:
            assert "pattern: release-artifacts-*" \
                in self._create_release(name), name

    def test_release_jobs_are_skipped_when_nothing_was_built(self):
        """download-artifact succeeds on a pattern that matches nothing, so
        a run where every leg failed would otherwise publish an empty
        release; the guard has to sit between the download and the
        softprops step."""
        for name in self.RELEASE_WORKFLOWS:
            section = self._create_release(name)
            assert "id: artifacts" in section, name
            assert "find artifacts -type f -print -quit" in section, name
            release_step = section.split("- name: Create Release")[1]
            assert "if: steps.artifacts.outputs.found == 'true'" \
                in release_step, name

    def test_rootfs_cache_release_uses_split_parts(self):
        workflow = self._read("build-rootfs-cache.yml")
        # A single rootfs archive breaks the day it exceeds the 2 GB
        # release-asset cap; the cache must stream into split parts.
        assert "split -b 1900m" in workflow
        assert "rootfs-cache-*.tar.zst.part-*" in workflow

    def test_iso_from_cache_reassembles_all_parts(self):
        workflow = self._read("build-iso-from-cache.yml")
        # The consumer must fetch every part of the rootfs-cache-latest
        # release, not just the first asset it finds.
        assert "releases/tags/rootfs-cache-latest" in workflow
        assert "head -n1" not in workflow
        assert "part_urls<<EOF" in workflow

    def test_release_workflow_publishes_compat_iso_pointer(self):
        workflow = Path(".github/workflows/release.yml").read_text()
        # The pointer must reach both the Actions artifact and the GitHub
        # release so releases/latest/download/lfs-installer.iso.pointer
        # stays a stable machine-readable alias.
        assert workflow.count("lfs-installer.iso.pointer") >= 3
        assert "download_url=https://github.com/${{ github.repository }}" \
            "/releases/download/${GITHUB_REF_NAME}/$ISO" in workflow


class TestResolveIsoNamePrecedesTheBuild:
    """Guardrails for the empty-iso_name artifact collapse.

    Project Looking Glass Builds #1 failed in the initramfs stage, and the
    only annotation on the run was
    `EACCES: permission denied, scandir '/tmp/lfs-build/build-release/etc/audit/plugins.d'`
    from actions/upload-artifact@v4.  The upload step runs `if: always()`, but
    `- name: Resolve ISO name` sat AFTER the build step with no condition, so
    on a failed build it was skipped and its output was empty: the first path
    entry `/tmp/lfs-build/build-release/${{ steps.iso_name.outputs.iso_name }}`
    collapsed to the bare rootfs directory, upload-artifact scandir'd the whole
    tree and died on the first root-owned 0750 directory audit-userspace
    installs in blfs/31.  The real failure was buried under it.
    """

    # The three matrix publishers whose upload step carries `if: always()`;
    # arm64-xfce.yml, release.yml and xfce-live-boot-iso.yml upload on the
    # implicit success(), so their upload never runs after a failed build.
    WORKFLOWS = ("looking-glass.yml", "nightly.yml", "weekly-full.yml")
    RESOLVE = "Resolve ISO name"
    BUILD = "Build release profile"
    UPLOAD = "Upload release artifacts"

    def _read(self, name):
        return Path(f".github/workflows/{name}").read_text()

    def _step(self, workflow, name):
        marker = f"- name: {name}"
        assert marker in workflow, f"step {name!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    @staticmethod
    def _commands(text):
        return "\n".join(line for line in text.splitlines()
                         if line.strip() and not line.strip().startswith("#"))

    def test_the_name_is_resolved_before_the_build_runs(self):
        for name in self.WORKFLOWS:
            workflow = self._read(name)
            assert workflow.index(f"- name: {self.RESOLVE}") < \
                workflow.index(f"- name: {self.BUILD}"), \
                f'{name} resolves the ISO name only on a leg that built one'

    def test_the_resolve_step_survives_an_earlier_failure(self):
        """A leg that failed before it must still upload its logs and any
        partial artifact under a real path, not a collapsed one."""
        for name in self.WORKFLOWS:
            step = self._step(self._read(name), self.RESOLVE)
            assert "if: always()" in step, name

    def test_the_resolve_step_can_never_cost_the_leg_its_iso(self):
        """It now precedes the build step, which has no `if: always()`, so an
        abort here would skip the build entirely: a diagnostic step must not
        become an artifact killer."""
        for name in self.WORKFLOWS:
            body = self._commands(self._step(self._read(name), self.RESOLVE))
            assert "set +e" in body, \
                f'{name}: the runner evaluates run: blocks as `bash -e`'
            assert "exit 1" not in body, \
                f'{name}: the resolve step must not be able to fail the leg'
            assert body.rstrip().endswith("exit 0"), \
                f'{name}: every path through the step must end in exit 0'
            # builder.py's _get_version() falls back to "dev" when VERSION is
            # unreadable; the step must never emit an empty name.
            assert "cat VERSION" in body, name
            assert 'BUILDER_VERSION="dev"' in body, name

    def test_the_upload_path_never_points_at_the_bare_rootfs(self):
        for name in self.WORKFLOWS:
            step = self._step(self._read(name), self.UPLOAD)
            assert "steps.iso_name.outputs.iso_name" in step, name
            assert "if-no-files-found: ignore" in step, name
            paths = step.split("path: |")[1].split("if-no-files-found")[0]
            offenders = [line.strip() for line in paths.splitlines()
                         if line.strip() in ("/tmp/lfs-build/build-release",
                                             "/tmp/lfs-build/build-release/")]
            assert offenders == [], (
                f'{name}: a bare rootfs path makes upload-artifact scandir '
                'the whole tree and die on the first root-owned directory')


class TestNightlyCoverageAndBootSmoke:
    """Guardrails for audit gaps G3/G4 and the QEMU boot smoke test.

    G3: GNOME/KDE/LXQt stages had zero CI coverage.  G4: only sysvinit
    was CI-proven.  Reliability: every regression since nightly #169
    was caught during the build, never by booting the artifact.
    """

    def _read(self, name):
        return Path(f".github/workflows/{name}").read_text()

    def test_nightly_matrix_covers_all_desktop_environments(self):
        workflow = self._read("nightly.yml")
        for profile in ("gnome", "kde", "lxqt"):
            assert f"profile: {profile}" in workflow, \
                f"{profile} has no nightly coverage"

    def test_nightly_matrix_covers_systemd(self):
        workflow = self._read("nightly.yml")
        assert "init: systemd" in workflow

    def test_pipelines_boot_artifacts_with_reusable_smoke_script(self):
        """All release pipelines must boot the artifact through
        tools/qemu-boot-smoke.sh; the old inline 90s variant swallowed
        QEMU failures (|| true) and passed -append without -kernel."""
        for name in ("nightly.yml", "release.yml",
                     "build-iso-from-cache.yml"):
            workflow = self._read(name)
            assert "tools/qemu-boot-smoke.sh" in workflow, name
            assert "timeout 90s qemu-system-x86_64" not in workflow, name

    def test_nightly_headless_profiles_accept_disk_image(self):
        """minimal/server ship no *live* ISO, so verify and the smoke test
        must still accept the disk image instead of failing.

        Since the Nightly #232 output-path fix they do ship an installer ISO
        from final/14, which the smoke test prefers; this guards the
        fallback that keeps a leg green when that ISO is absent.
        """
        workflow = self._read("nightly.yml")
        assert "build-release.img" in workflow


class TestNightlyRootfsPaths:
    """builder.py sets LFS to the resolved output directory, so the rootfs
    *is* build-release/.  build-release/image/ is created empty by
    prepare_environment() and populated by nothing, yet nightly.yml used it
    for the kernel lookup, the rootfs export and the QEMU smoke test.
    """

    def _read(self, name):
        return Path(f".github/workflows/{name}").read_text()

    def test_no_command_references_the_phantom_image_dir(self):
        workflow = self._read("nightly.yml")
        offenders = [
            line.strip() for line in workflow.splitlines()
            if "build-release/image" in line and not line.strip().startswith("#")
        ]
        assert offenders == [], f"phantom image/ path still used: {offenders}"

    def test_kernel_lookup_uses_the_real_boot_dir(self):
        """final/13, final/14, final/15 and final/16 all install into
        $LFS/boot; looking anywhere else finds no kernel."""
        workflow = self._read("nightly.yml")
        assert 'find /tmp/lfs-build/build-release/boot -name "vmlinuz*"' \
            in workflow

    def test_rootfs_export_tars_the_rootfs_and_skips_scaffolding(self):
        workflow = self._read("nightly.yml")
        assert "-C /tmp/lfs-build/build-release \\" in workflow
        for excluded in ("sources", "logs", "live", "image"):
            assert f"--exclude=./{excluded}" in workflow, excluded
        # Parts must be written outside the tree tar is reading, otherwise
        # the archive tries to contain its own growing output.
        assert workflow.index('"/tmp/lfs-build/rootfs-${SUFFIX}.tar.zst.part-"') \
            < workflow.index("sudo mv /tmp/lfs-build/rootfs-")

    def test_qemu_smoke_points_at_the_rootfs_tree(self):
        workflow = self._read("nightly.yml")
        assert "bash tools/qemu-boot-smoke.sh /tmp/lfs-build/build-release.img \\\n" \
            "              /tmp/lfs-build/build-release\n" in workflow


class TestBasePrefixCache:
    """Guardrails for the nightly base prefix cache.

    All thirteen nightly jobs rebuilt the same 2h15m prefix (host-check
    through lfs-system) before any of them could do anything
    profile-specific.  build-base-cache.yml publishes that prefix once per
    (init, arch) pair; nightly.yml restores it and resumes.  Each assertion
    below protects one way this could quietly stop being true.
    """

    KEY_PATHS = (
        "host",
        "lfs/05a-build-lfs-basic.sh",
        "lfs/05b-build-lfs-system.sh",
        "config",
        "packages/sources.list",
        "packages/custom-sources.list",
        "builder.py",
        "VERSION",
    )

    def _read(self, name):
        return Path(f".github/workflows/{name}").read_text()

    def _step(self, workflow, name):
        """Slice out one step so ordering assertions stay local to it."""
        marker = f"- name: {name}\n"
        assert marker in workflow, f"step {name!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    def _key_block(self, workflow):
        start = workflow.index("git ls-tree -r HEAD --")
        return workflow[start:workflow.index("cut -c1-12", start)]

    def test_publisher_and_consumer_hash_identical_inputs(self):
        """A nightly must never restore a base built from other inputs.

        The two key computations are byte-identical on purpose: if one
        drifts, every job silently misses the cache and nobody notices
        until the wall-clock budget is gone again.
        """
        publisher = self._read("build-base-cache.yml")
        nightly = self._read("nightly.yml")
        for name, workflow in (("publisher", publisher), ("nightly", nightly)):
            assert "| sha256sum | cut -c1-12" in workflow, name
            block = self._key_block(workflow)
            for path in self.KEY_PATHS:
                assert path in block, f"{path} missing from the {name} key"
        assert self._key_block(publisher) == self._key_block(nightly)

    def test_both_workflows_agree_on_the_boundary_stage(self):
        publisher = self._read("build-base-cache.yml")
        nightly = self._read("nightly.yml")
        assert "BASE_STAGE: display-manager" in publisher
        assert '--stop-after "$BASE_STAGE"' in publisher
        published_resume = publisher.split("RESUME_STAGE: ")[1].splitlines()[0]
        consumed_resume = nightly.split("BASE_CACHE_RESUME_STAGE: ")[1].splitlines()[0]
        assert published_resume.strip() == consumed_resume.strip() == "build-kernel"

    def test_canary_excludes_exactly_minimal_sysvinit_x86_64(self):
        """One job must keep proving the from-scratch path every night,
        otherwise a broken publisher would go unnoticed until everything
        depended on it."""
        workflow = self._read("nightly.yml")
        assert "USE_BASE_CACHE: ${{ !(matrix.profile == 'minimal' " \
            "&& matrix.init == 'sysvinit' && matrix.arch == 'x86_64') }}" \
            in workflow
        assert "if: env.USE_BASE_CACHE == 'true'" in workflow

    def test_restore_verifies_the_checksum_before_extracting(self):
        """The package-cache step downloads SHA256SUMS and never checks it;
        an unverified multi-GB rootfs is not an acceptable repeat."""
        step = self._step(self._read("nightly.yml"), "Restore base prefix cache")
        assert 'sha256sum -c "${PREFIX}.sha256"' in step
        assert "--xattrs" in step
        assert step.index("sha256sum -c") < step.index("sudo tar --zstd")

    def test_restore_extracts_into_the_rootfs_not_the_phantom_dir(self):
        step = self._step(self._read("nightly.yml"), "Restore base prefix cache")
        assert "-xf - -C /tmp/lfs-build/build-release" in step
        # The lfs uid is not guaranteed identical across runners.
        assert "sudo chown -R \"$(id -u lfs):$(id -g lfs)\"" in step

    def test_cache_miss_degrades_to_a_full_build(self):
        """A missing, corrupt or superseded cache must cost wall time, not
        the nightly itself."""
        step = self._step(self._read("nightly.yml"), "Restore base prefix cache")
        assert "HIT=false" in step
        assert 'echo "hit=${HIT}" >> "$GITHUB_OUTPUT"' in step
        assert "exit 1" not in step

    def test_resume_is_gated_on_a_verified_hit(self):
        step = self._step(
            self._read("nightly.yml"),
            "Build release profile ${{ matrix.profile }} / ${{ matrix.init }}"
            " / ${{ matrix.arch }}")
        assert 'RESUME_ARGS=""' in step
        guard = 'if [ "${{ steps.base_cache.outputs.hit }}" == "true" ]; then'
        assert guard in step
        assert step.index(guard) < step.index('RESUME_ARGS="--resume-from')
        assert step.count("--resume-from") == 1
        assert "$RESUME_ARGS \\" in step

    def test_disk_image_is_recreated_after_a_restore(self):
        """Headless profiles verify and smoke-boot build-release.img, which
        only host/03 creates; a restored rootfs does not contain it.

        Resuming and stopping on the same stage runs host/03 alone.
        Letting host/02 run as well would rebuild $LFS/tools, which
        lfs/05b removes once the system is self-hosting.
        """
        workflow = self._read("nightly.yml")
        step = self._step(workflow, "Recreate disk image after cache restore")
        assert "if: steps.base_cache.outputs.hit == 'true'" in step
        assert '--resume-from "$BASE_CACHE_IMAGE_STAGE"' in step
        assert '--stop-after "$BASE_CACHE_IMAGE_STAGE"' in step
        assert "BASE_CACHE_IMAGE_STAGE: disk-image" in workflow
        # The image must exist before the real build resumes past the
        # prefix, otherwise the job rebuilds what it just restored.
        assert workflow.index("Recreate disk image after cache restore") \
            < workflow.index("Build release profile")

    def test_publisher_verifies_the_prefix_before_publishing(self):
        """A hollow cache would poison every job that restores it."""
        workflow = self._read("build-base-cache.yml")
        for check in ("test -x usr/bin/gcc", "test -x bin/bash",
                      "test -f etc/passwd", "test ! -d tools"):
            assert check in workflow, check
        assert workflow.index("test ! -d tools") \
            < workflow.index("softprops/action-gh-release@v2")

    def test_publisher_excludes_the_build_scaffolding(self):
        """sources/ and logs/ share $LFS with the rootfs and are several GB
        of tarballs the consumer re-downloads anyway."""
        workflow = self._read("build-base-cache.yml")
        for excluded in ("sources", "logs", "cache", "backups", "live",
                         "image", "tools", "packages"):
            assert f"--exclude=./{excluded}" in workflow, excluded

    def test_publisher_prunes_superseded_assets(self):
        """base-cache-latest is a rolling tag; without pruning it grows by
        one full prefix every time the key changes."""
        workflow = self._read("build-base-cache.yml")
        assert "gh release delete-asset base-cache-latest" in workflow
        assert "tag_name: base-cache-latest" in workflow
        assert "prerelease: true" in workflow

    def test_nightly_budget_guards(self):
        """480 sits above GitHub's hard 6 h cap, so the platform killed
        runaway jobs before the log-upload step could run."""
        workflow = self._read("nightly.yml")
        assert "timeout-minutes: 480" not in workflow
        assert "timeout-minutes: 330" in workflow
        assert "group: nightly-builds" in workflow
        assert "cancel-in-progress: false" in workflow

    def test_publisher_covers_sysvinit(self):
        """The producer currently publishes the sysvinit prefix only."""
        workflow = self._read("build-base-cache.yml")
        assert "init: [sysvinit]" in workflow
        assert "arch: [x86_64]" in workflow

    @staticmethod
    def _indent(line):
        return len(line) - len(line.lstrip())

    def _continuations(self, workflow):
        """Yield (lineno, line, next line) for each backslash continuation."""
        lines = workflow.split("\n")
        for i, line in enumerate(lines[:-1]):
            nxt = lines[i + 1]
            if line.rstrip().endswith("\\") and nxt.strip():
                yield i + 1, line, nxt

    def test_shell_continuations_use_the_repository_indent(self):
        """Every workflow indents a backslash continuation by 0 or 2 spaces.

        Ragged deltas - and a continuation that dedents below the command it
        belongs to - read as broken indentation in review even though YAML
        and bash both accept them, so they survive every other gate.
        """
        offenders = []
        for name in ("nightly.yml", "build-base-cache.yml", "looking-glass.yml"):
            for lineno, line, nxt in self._continuations(self._read(name)):
                delta = self._indent(nxt) - self._indent(line)
                if delta not in (0, 2):
                    offenders.append(f"{name}:{lineno} delta {delta:+d}")
        assert offenders == [], offenders

    def test_sidecar_metadata_is_written_without_a_heredoc(self):
        """A heredoc body has to sit at the shell's own column to survive
        the YAML block dedent, which is indistinguishable from an
        indentation mistake.  printf in a brace group avoids the ambiguity.

        The version also has to come from the authoritative VERSION file by
        absolute path: the step used to cd into /tmp/base-cache and import
        builder, which is not on sys.path from there.
        """
        step = self._step(self._read("build-base-cache.yml"),
                          "Write cache metadata sidecar")
        assert "<<EOF" not in step
        assert "from builder import" not in step
        assert "cat /tmp/lfs-build/VERSION" in step
        assert '} > "/tmp/base-cache/${PREFIX}.json"' in step


class TestNightly221PostBuildPrivileges:
    """Every nightly step runs as the unprivileged runner user, but the
    rootfs is installed from inside a chroot, so build-release/ and most
    of what it holds are root-owned.

    Nightly #221 completed the entire build for three profiles (both
    minimal jobs and arm64/x86_64) and then lost all three in the first
    post-build step on "cp: cannot create regular file
    '/tmp/lfs-build/build-release/vmlinuz-...': Permission denied".  The
    same defect was latent in the three steps that follow it, which no
    profile had ever reached.
    """

    def _read(self, name):
        return Path(f".github/workflows/{name}").read_text()

    def _step(self, name):
        workflow = self._read("nightly.yml")
        marker = f"- name: {name}\n"
        assert marker in workflow, f"step {name!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    def test_kernel_copy_and_checksum_are_privileged(self):
        step = self._step("Verify kernel and boot artifact")
        assert 'sudo cp "$KERNEL_SRC"' in step
        assert '| sudo tee "SHA256SUMS-${SUFFIX}"' in step
        # A bare redirection creates the file as the runner user and dies
        # on the root-owned directory exactly like the cp did.
        assert '> "SHA256SUMS-${SUFFIX}"' not in step

    def test_compat_pointer_write_is_privileged(self):
        step = self._step("Create compat ISO pointer")
        assert "| sudo tee lfs-installer.iso.pointer" in step
        assert "} > lfs-installer.iso.pointer" not in step

    def test_rootfs_checksum_append_is_privileged(self):
        """SHA256SUMS is created root-owned by the kernel step, so the
        rootfs parts have to be appended through the same privilege."""
        step = self._step("Export split rootfs tarball")
        assert '| sudo tee -a "SHA256SUMS-${SUFFIX}"' in step
        assert '>> "SHA256SUMS-${SUFFIX}"' not in step

    def test_artifact_renames_are_privileged(self):
        """Renaming needs write permission on the containing directory,
        which the runner user does not have."""
        step = self._step("Rename shared-name artifacts per profile")
        assert 'sudo mv build_info.json "build_info-${SUFFIX}.json"' in step
        assert 'sudo mv sbom.spdx.json "sbom-${SUFFIX}.spdx.json"' in step
        assert 'sudo mv "$f" "lpm-repo/$(basename "$f")-${SUFFIX}"' in step
        # No unprivileged top-level mv may survive the fix.
        assert "\n          mv " not in step


class TestBaseCacheRun7VerifyStep:
    """build-base-cache #7 built two complete 21G prefixes, 2h each, and
    published neither: the verification step's informational size report
    walked the rootfs as the runner user, could not read the directories
    the chroot created root-only (./var/cache/ldconfig is mode 700) and
    exited non-zero, which failed the step even though every real check
    above it had passed.
    """

    def _step(self):
        workflow = Path(".github/workflows/build-base-cache.yml").read_text()
        marker = "- name: Verify the base prefix is real\n"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    def test_size_report_cannot_abort_the_step(self):
        step = self._step()
        assert "sudo du -sh . || true" in step
        # An unprivileged du both under-reports and fails the step.
        assert "\n          du -sh .\n" not in step

    def test_real_checks_still_gate_the_publish(self):
        """Tolerating the size report must not weaken the verification:
        the prefix content checks are what stop a hollow cache from
        poisoning every nightly that restores it."""
        step = self._step()
        for check in ("test -x usr/bin/gcc", "test -x bin/bash",
                      "test -f etc/passwd", "test ! -d tools"):
            assert check in step, check
            assert step.index(check) < step.index("sudo du -sh ."), check


class TestAarch64MovedToNativeRunners:
    """Emulated aarch64 cannot finish at any stage timeout.

    Nightly #221's aarch64 job built 14 of the 86 packages x86_64's
    lfs-system does in 59m33s, was still compiling 4h20m into that stage,
    and was cancelled at the 5h30m workflow budget; a log-volume projection
    puts the stage near 11h against GitHub's hard 6h per-job cap.  The
    10800s --stage-timeout this repo briefly shipped in both scheduled
    aarch64 workflows therefore only turned a 2h kill into a 3h one, so it
    is gone again and the builds moved to native ARM runners instead.

    cross-compile.yml stays on x86_64 and stops after the toolchain: a
    native ARM runner cannot prove cross-compilation, and arm64-xfce.yml
    now covers the real aarch64 system.
    """

    ARM64_WORKFLOWS = ("arm64-xfce.yml", "cross-compile.yml")

    def _read(self, name):
        return Path(f".github/workflows/{name}").read_text()

    def _step(self, workflow, name):
        marker = f"- name: {name}\n"
        assert marker in workflow, f"step {name!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    @staticmethod
    def _commands(text):
        """The workflow's or step's live lines, with the comments dropped.

        Both workflows name qemu-user-static and --stage-timeout in comments
        explaining their removal, so a whole-file substring test would fail
        on accurate documentation instead of on a real regression.
        """
        return [line for line in text.splitlines()
                if line.strip() and not line.strip().startswith("#")]

    def test_the_reverted_stage_timeout_does_not_survive(self):
        """Any budget large enough to matter is still far smaller than the
        ~11h emulation needs, so it buys an extra hour of CI and the same
        failure with a different number in the message."""
        for name in self.ARM64_WORKFLOWS:
            offenders = [line for line in self._commands(self._read(name))
                         if "--stage-timeout" in line]
            assert offenders == [], f"{name}: {offenders}"

    def test_arm64_xfce_builds_on_a_native_arm_runner(self):
        workflow = self._read("arm64-xfce.yml")
        assert "runs-on: ubuntu-24.04-arm" in workflow
        # The job budget must stay under the platform's 6h cap, or the job
        # is killed without ever reaching the log upload.
        assert "timeout-minutes: 330" in workflow

    def test_cross_compile_stays_on_x86_64_and_stops_at_the_toolchain(self):
        workflow = self._read("cross-compile.yml")
        assert "runs-on: ubuntu-latest" in workflow
        assert "--stop-after toolchain" in workflow
        # Nightly #221 measured 29m before the toolchain stage and 40m for
        # it; 150 covers that plus an uncached source download and stays
        # clear of the cap where the platform kills the job silently.
        assert "timeout-minutes: 150" in workflow
        # It genuinely cross-compiles, so the emulator stays installed for
        # the execution probe - unlike the two native ARM jobs.
        assert "qemu-user-static" in workflow

    def test_nightly_derives_the_runner_from_the_target_arch(self):
        """A `runner` matrix dimension would leave the six include entries
        partial, and an entry resolving to no runner fails the job."""
        workflow = self._read("nightly.yml")
        assert ("runs-on: ${{ matrix.arch == 'aarch64' && "
                "'ubuntu-24.04-arm' || 'ubuntu-latest' }}") in workflow
        assert "\n        runner:" not in workflow

    def test_no_native_arm_job_installs_an_emulator(self):
        """host/00-setup-qemu.sh now exits early when `uname -m` matches the
        target, so an installed emulator would only offer a way to regress
        into a build ~27x slower - and its absence makes that fail loudly."""
        for name, step in (("arm64-xfce.yml", "Install dependencies"),
                           ("nightly.yml", "Install ARM64 cross tools")):
            body = self._step(self._read(name), step)
            offenders = [line for line in self._commands(body)
                         if "qemu-user-static" in line]
            assert offenders == [], f"{name}: {offenders}"

    def test_cross_compile_verifies_the_toolchain_not_an_image(self):
        """--stop-after toolchain produces no image, so the image check this
        step replaced could only ever exit 1."""
        workflow = self._read("cross-compile.yml")
        assert "lfs-installer.img" not in workflow
        step = self._step(workflow, "Verify the cross toolchain")
        # The same three binaries host/04-build-toolchain.sh's own
        # check_toolchain() uses to decide the toolchain is already built.
        assert "for tool in gcc ld as; do" in step
        assert '[ ! -x "$TOOLS/$TGT-$tool" ]' in step
        # A cross toolchain that emits x86_64 has proved nothing.
        assert "readelf -h /tmp/probe | grep 'Machine:.*AArch64'" in step

    def test_cross_compile_logs_survive_a_failure(self):
        workflow = self._read("cross-compile.yml")
        step = self._step(workflow, "Upload cross toolchain logs")
        assert "if: always()" in step
        assert "build-arm64/logs/" in step
        # Walking the root-owned tree as the runner user is what failed
        # build-base-cache #7's verification, so it stays out of the upload.
        assert "/build-arm64/image" not in workflow

    def test_download_resilience_matches_nightly(self):
        """The 30s/3-attempt defaults are what made a degraded GNU mirror
        unrecoverable; nightly.yml already asks for 600s and 5 attempts."""
        for name in self.ARM64_WORKFLOWS:
            workflow = self._read(name)
            assert "--download-timeout 600" in workflow, name
            assert "--download-retries 5" in workflow, name


class TestSameArchQemuSkip:
    """host/00-setup-qemu.sh ran whenever CROSS_COMPILE was set, and
    builder.py sets cross_compile for any --arch other than x86_64 - on a
    host that already is that arch included.  On a native ARM runner the
    stage would demand a qemu-aarch64-static it has no use for, exit 1 when
    it is missing, and register a binfmt_misc handler for the host's own
    architecture.
    """

    def _script(self):
        return Path("host/00-setup-qemu.sh").read_text()

    def test_same_arch_exits_before_any_emulator_work(self):
        script = self._script()
        assert 'HOST_ARCH="$(uname -m)"' in script
        guard = '[ "$HOST_ARCH" = "$TARGET_ARCH" ]'
        assert guard in script
        # Ordering is the whole point: a guard placed after the install or
        # the registration prevents nothing.
        start = script.index(guard)
        assert start < script.index("apt-get install -y -qq qemu-user-static")
        assert start < script.index("binfmt_misc/register")
        assert start < script.index('command -v "$QEMU_BIN"')

    def test_guard_survives_an_unset_arch(self):
        """TARGET_ARCH defaults to aarch64, so the guard still fires on an
        ARM runner if builder.py ever stops exporting ARCH."""
        assert 'TARGET_ARCH="${ARCH:-aarch64}"' in self._script()


class TestThirdPartyAptCdnResilience:
    """build-base-cache #17 lost both matrix jobs 57 seconds in, before the
    base cache key had even been computed.

    `sudo apt-get update` aborted with exit 100 on a "Hash Sum mismatch"
    from dl.google.com: Google's Release file had been created 7h after the
    Packages.gz it described, so apt read two halves of one repository from
    different points in an asynchronous republish.  Nothing here installs
    Chrome or anything from Microsoft's repo - every package these
    workflows ask for comes from Ubuntu's own main/universe, and the "Free
    disk space" step deletes /usr/share/dotnet outright - so the
    third-party sources the ubuntu-latest image ships are pure exposure.
    The retry covers what is left, because this step gates hours of work.
    """

    SOURCES = ("google-chrome*.list", "*microsoft*.list")

    INSTALL_STEPS = (("build-base-cache.yml", "Install dependencies"),
                     ("nightly.yml", "Install dependencies"))

    LOOP = "for attempt in 1 2 3; do"

    def _read(self, name):
        return Path(f".github/workflows/{name}").read_text()

    def _step(self, workflow, name):
        marker = f"- name: {name}\n"
        assert marker in workflow, f"step {name!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    @staticmethod
    def _commands(text):
        """Live lines only.  Both workflows name the removed sources in the
        comments explaining their removal, so a whole-file substring test
        would pass on the prose describing the fix instead of on the fix.
        """
        return [line.strip() for line in text.splitlines()
                if line.strip() and not line.strip().startswith("#")]

    @staticmethod
    def _first(lines, needle):
        return min(i for i, line in enumerate(lines) if needle in line)

    def test_the_third_party_sources_are_dropped_before_the_update(self):
        """Ordering is the whole point: removing a source after apt has
        already read it prevents nothing."""
        for name, step_name in self.INSTALL_STEPS:
            lines = self._commands(self._step(self._read(name), step_name))
            update = self._first(lines, "apt-get update")
            for source in self.SOURCES:
                removals = [i for i, line in enumerate(lines)
                            if line.startswith("sudo rm -f") and source in line]
                assert removals, f"{name}: {source} is never removed"
                assert min(removals) < update, \
                    f"{name}: {source} is removed after the update"

    def test_the_update_is_retried_instead_of_run_once(self):
        """A single bare `sudo apt-get update` is exactly what killed #17."""
        for name, step_name in self.INSTALL_STEPS:
            lines = self._commands(self._step(self._read(name), step_name))
            assert "sudo apt-get update" not in lines, \
                f"{name}: a bare, unretried apt-get update survived"
            assert self.LOOP in lines, name
            assert "if sudo apt-get update; then" in lines, name
            assert lines.index(self.LOOP) \
                < lines.index("if sudo apt-get update; then"), name
            # The retry has to precede the install it feeds.
            assert self._first(lines, "apt-get update") \
                < self._first(lines, "apt-get install"), name

    def test_the_post_build_qemu_step_survives_a_transient_mirror_error(self):
        """This step runs after a multi-hour build, so one bad Packages.gz
        here discards the whole job's work rather than 57 seconds of it."""
        step = self._step(self._read("nightly.yml"),
                          "Boot artifact in QEMU (smoke test)")
        lines = self._commands(step)
        assert "sudo apt-get update" not in lines
        assert self.LOOP in lines
        assert lines.index(self.LOOP) \
            < lines.index("sudo apt-get install -y qemu-system-x86")

    def test_resilience_does_not_become_masking(self):
        """Surviving a transient CDN error must not mean surviving a
        permanently broken mirror: after the third attempt the step still
        fails loudly, otherwise the build proceeds without its toolchain and
        dies hours later on an unrelated error."""
        for name, step_name in self.INSTALL_STEPS:
            lines = self._commands(self._step(self._read(name), step_name))
            assert any('[ "$attempt" -eq 3 ]' in line for line in lines), name
            assert "exit 1" in lines, f"{name}: the loop never gives up loudly"
            # `|| true` on the update would swallow every failure, including
            # a genuinely unreachable archive.
            offenders = [line for line in lines
                         if "apt-get update" in line and "|| true" in line]
            assert offenders == [], f"{name}: {offenders}"


class TestNightly232IsoArtifacts:
    """Nightly #232 published no ISO for any profile, and never an arm64 one.

    builder.py exports LFS as its --output directory, so the rootfs *is*
    build-release/ and final/14 writes the ISO there.  Two consequences the
    workflows had to catch up with:

    * every leg now runs the installer stage, including the aarch64 ones,
      which needs /usr/lib/grub/arm64-efi/ (grub-efi-arm64-bin, not the
      amd64 package the runner image happens to carry) and a static busybox
      that busybox.net does not publish for aarch64 at all,
    * the cache chain was broken at both ends: build-rootfs-cache.yml tarred
      `image/`, which prepare_environment() creates empty and nothing ever
      populates, so it published a near-empty archive, and
      build-iso-from-cache.yml extracted to and looked for the kernel in the
      same phantom directory - guaranteeing a failure at "Validate cache
      content" no matter what the producer shipped.
    """

    # Legs that build for aarch64 and therefore run final/14's UEFI path.
    AARCH64_WORKFLOWS = ("nightly.yml", "weekly-full.yml", "arm64-xfce.yml")
    # Legs that build for x86_64 and run final/14's BIOS+UEFI hybrid path.
    X86_64_WORKFLOWS = ("nightly.yml", "weekly-full.yml",
                        "build-iso-from-cache.yml")
    CACHE_WORKFLOWS = ("build-rootfs-cache.yml", "build-iso-from-cache.yml")

    def _read(self, name):
        return Path(f".github/workflows/{name}").read_text()

    def _step(self, workflow, name):
        """Slice out one step so assertions stay local to it."""
        marker = f"- name: {name}\n"
        assert marker in workflow, f"step {name!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    @staticmethod
    def _commands(text):
        """Live lines only: every package below is also named in a comment
        explaining why it is needed, so a whole-file substring test would
        pass on documentation alone."""
        return "\n".join(line for line in text.splitlines()
                         if line.strip() and not line.strip().startswith("#"))

    def test_aarch64_legs_install_arm64_grub_and_static_busybox(self):
        """final/14 preflights /usr/lib/grub/arm64-efi/modinfo.sh and final/12
        refuses a target with no static busybox.

        Both abort the stage, and both abort it at the *end* of a multi-hour
        build.  grub-efi-amd64-bin cannot satisfy the arm64 preflight, and
        busybox.net publishes prebuilt statics for i686 and x86_64 only, so
        there is nothing for final/12 to download on an ARM runner.
        """
        for name in self.AARCH64_WORKFLOWS:
            workflow = self._read(name)
            if "matrix.arch" in workflow:
                step = self._step(workflow, "Install ARM64 cross tools")
                assert "if: matrix.arch == 'aarch64'" in step, name
                body = self._commands(step)
            else:
                # arm64-xfce.yml has a single unconditional leg on a native
                # ARM runner.
                body = self._commands(self._step(workflow,
                                                 "Install dependencies"))
            for package in ("grub-efi-arm64-bin", "busybox-static"):
                assert package in body, f"{name}: {package} is not installed"

    def test_x86_64_legs_pin_their_own_grub_efi_modules(self):
        """The runner image has carried /usr/lib/grub/x86_64-efi/ so far, but
        relying on that made a base-image rotation capable of failing every
        x86_64 leg at the last stage of a multi-hour build.
        """
        for name in self.X86_64_WORKFLOWS:
            workflow = self._read(name)
            if "matrix.arch" in workflow:
                step = self._step(workflow, "Install x86_64 GRUB EFI modules")
                assert "if: matrix.arch == 'x86_64'" in step, name
                body = self._commands(step)
            else:
                body = self._commands(self._step(workflow,
                                                 "Install dependencies"))
            assert "grub-efi-amd64-bin" in body, \
                f"{name}: grub-efi-amd64-bin is not installed"
            # amd64 and arm64 GRUB modules are separate packages; installing
            # both on one leg would leave final/14 picking whichever the
            # architecture case selected, masking a wrong --arch.
            assert "grub-efi-arm64-bin" not in body, \
                f"{name}: an x86_64 leg must not install the arm64 modules"

    def test_cache_chain_no_longer_uses_the_phantom_image_dir(self):
        """`image/` is created empty by prepare_environment() and populated by
        nothing, so a producer tarring it publishes an empty archive and a
        consumer looking in it can never validate one.

        `--exclude=./image` is the one legitimate mention: it keeps the empty
        directory out of the rootfs tarball.
        """
        for name in self.CACHE_WORKFLOWS:
            offenders = [
                line.strip()
                for line in self._commands(self._read(name)).splitlines()
                if "image/" in line
            ]
            assert offenders == [], f"{name}: phantom image/ path: {offenders}"

    def test_rootfs_cache_producer_pins_the_architecture(self):
        """The producer must state the architecture it runs on.

        config/build.conf used to ship architecture=aarch64 with
        cross_compile=true, and the xfce profile overrides neither, so a
        leg without --arch cross-compiled an arm64 system on an x86_64
        runner and published a rootfs build-iso-from-cache.yml could never
        boot.  The preset is native now, but a target inherited from a file
        is still not a pin: --arch x86_64 says what the runner is.
        """
        step = self._step(self._read("build-rootfs-cache.yml"),
                          "Build LFS root filesystem")
        assert "--arch x86_64" in self._commands(step), \
            "the producer must pin the architecture it runs on"

    def test_rootfs_cache_producer_keeps_the_switch_root_mount_points(self):
        """This archive is re-extracted and booted, unlike nightly's rootfs
        export which is only ever unpacked for inspection.

        busybox switch_root MS_MOVEs /dev, /proc, /sys and /run into the new
        root and fails outright when the mount points are absent, so the
        producer has to exclude `dir/*` and not `dir`.
        """
        workflow = self._commands(self._read("build-rootfs-cache.yml"))
        # Guards an existing release-workflow invariant: a single archive
        # breaks the day it exceeds the 2 GB release-asset cap.
        assert "split -b 1900m" in workflow
        assert "-C /tmp/lfs-build/build-release" in workflow, \
            "the producer must tar the rootfs itself"
        for mountpoint in ("proc", "sys", "dev", "run"):
            assert f"--exclude=./{mountpoint}/*" in workflow, \
                f"{mountpoint}/ must be emptied, not removed"
            assert f"--exclude=./{mountpoint} " not in workflow, \
                f"removing {mountpoint} breaks switch_root in the consumer"

    def test_arm64_xfce_looks_for_the_versioned_iso_name(self):
        """get_iso_name() produces lfs-{version}-{profile}-{arch}-{init}.iso.

        Guessing lfs-installer.iso would only ever find the
        backward-compatibility symlink build() leaves behind, which
        upload-artifact is not required to follow.
        """
        workflow = self._read("arm64-xfce.yml")
        step = self._step(workflow, "Resolve ISO name")
        assert "from builder import __version__" in self._commands(step), \
            "the ISO name must come from the same version builder.py uses"
        assert "steps.iso_name.outputs.iso_name" in workflow, \
            "the verify and upload steps must use the resolved name"
        offenders = [line.strip()
                     for line in self._commands(workflow).splitlines()
                     if "lfs-installer.iso" in line]
        assert offenders == [], f"hardcoded fallback name: {offenders}"

    def test_nightly_boots_the_iso_it_can_now_find(self):
        """The smoke test prefers the ISO and falls back to the disk image.

        Before the output-path fix the ISO was never at $ISO_PATH, so every
        leg silently took the fallback and the published artifact was never
        the thing being booted.
        """
        step = self._step(self._read("nightly.yml"),
                          "Boot artifact in QEMU (smoke test)")
        body = self._commands(step)
        assert 'ISO_PATH="/tmp/lfs-build/build-release/' \
            '${{ steps.iso_name.outputs.iso_name }}"' in body
        assert body.index('if [ -f "$ISO_PATH" ]') < \
            body.index("build-release.img \\"), \
            "the ISO must be tried before the disk-image fallback"


class TestPackagesCachePurge:
    """Guardrails for the `packages-cache-latest` release-asset purge.

    softprops/action-gh-release only adds or overwrites assets, so a
    generation that splits into fewer parts than the previous one leaves
    the older tails attached to the release: 2026-09-01 published two
    parts and the 2026-08-03 part-02..04 were still there.  Every
    consumer downloads the whole `lfs-packages-part-*.tar.gz` set and cats
    it into one tar stream, so each job of each build paid for two cache
    generations and GNU tar's end-of-archive marker was the only thing
    keeping the older one from being unpacked over the newer.
    """

    WORKFLOW = "cache-packages.yml"
    PURGE = "Drop superseded cache parts"
    UPLOAD = "Upload packages to GitHub Release"

    def _read(self):
        return Path(f".github/workflows/{self.WORKFLOW}").read_text()

    def _step(self, workflow, name):
        """Slice out one step so assertions stay local to it."""
        marker = f"- name: {name}\n"
        assert marker in workflow, f"step {name!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    @staticmethod
    def _commands(text):
        """Live lines only, so an assertion cannot pass on a comment."""
        return "\n".join(line for line in text.splitlines()
                         if line.strip() and not line.strip().startswith("#"))

    def _purge(self):
        return self._commands(self._step(self._read(), self.PURGE))

    def test_purge_runs_after_the_upload(self):
        """Deleting first would open a window where the release holds no
        complete archive set, and a build starting inside it would restore
        a truncated cache."""
        workflow = self._read()
        assert workflow.index(f"- name: {self.UPLOAD}") < \
            workflow.index(f"- name: {self.PURGE}")
        assert "if: success()" in self._step(workflow, self.PURGE), \
            "a failed upload must not be followed by a purge"

    def test_purge_counts_the_parts_this_generation_produced(self):
        """The cut-off has to come from the freshly built parts, not from
        the release itself: reading it back would keep every stale asset
        it was meant to remove."""
        body = self._purge()
        assert "new_parts=$(find /tmp/artifacts -maxdepth 1 " \
            "-name 'lfs-packages-part-*.tar.gz' | wc -l)" in body
        # `ls` would abort the step on a glob that matches nothing, and
        # `find | wc -l` is what the producer's own split step relies on.
        assert "ls /tmp/artifacts" not in body

    def test_purge_only_touches_numbered_part_assets(self):
        """SHA256SUMS lives on the same release and every consumer
        downloads it alongside the parts."""
        body = self._purge()
        assert "case \"$asset\" in" in body
        assert "lfs-packages-part-*.tar.gz) ;;" in body
        assert "*) continue ;;" in body
        assert "delete-asset packages-cache-latest \"$asset\"" in body

    def test_purge_compares_the_part_index_as_a_decimal_number(self):
        """Parts are zero-padded to two digits, so `08` and `09` are not
        valid octal: without the 10# prefix the arithmetic expansion fails
        and the step dies on exactly the asset it wanted to drop."""
        body = self._purge()
        assert "index=${asset#lfs-packages-part-}" in body
        assert "index=${index%.tar.gz}" in body
        assert '[ "$((10#$index))" -ge "$new_parts" ]' in body

    def test_purge_keeps_every_part_this_generation_published(self):
        """`-ge` is the boundary that matters: part-00..part-(n-1) are the
        new set, so anything strictly below the count must survive."""
        body = self._purge()
        assert '"$((10#$index))" -ge "$new_parts"' in body
        assert "-lt" not in body and "-le" not in body
        # Non-interactive and non-fatal: a token without contents:write or
        # a transient API error must not fail a cache that just uploaded.
        assert "--yes || true" in body

    def test_purge_tolerates_a_release_that_does_not_exist_yet(self):
        """The first run of the workflow publishes the release in the step
        above; on a fork or after a manual deletion the view call finds
        nothing and the loop has to stay empty instead of failing."""
        body = self._purge()
        assert "gh release view packages-cache-latest" in body
        assert "--json assets --jq '.assets[].name' 2>/dev/null || true" \
            in body
        assert "for asset in $assets; do" in body


class TestLg3dPrivateSourcePreDownload:
    """Guardrails for the `Pre-download private ProjectLookingGlass source`
    step in looking-glass.yml.

    ProjectLookingGlass is a private repo, so builder.py's unauthenticated
    urllib fetch of its custom-sources.list pin 404s and blfs/30 aborts on a
    missing ProjectLookingGlass-*.tar.gz (lg3d Nightly #63).  The step pulls
    the tarball through the authenticated API and stages it under the name
    _archive_filename() derives.  Run 41298802966 then died with
    `curl: (23) ... on write of 585 bytes`: build-release/sources is created
    lfs-owned by the "Link cached packages" step, so the unprivileged runner
    could not curl straight into it.  The download must go to a runner-writable
    temp and be sudo-placed, never written directly into the lfs-owned dir.
    """

    WORKFLOW = "looking-glass.yml"
    STEP = "Pre-download private ProjectLookingGlass source"

    def _read(self):
        return Path(f".github/workflows/{self.WORKFLOW}").read_text()

    def _step(self, workflow, name):
        marker = f"- name: {name}\n"
        assert marker in workflow, f"step {name!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    @staticmethod
    def _commands(text):
        return "\n".join(line for line in text.splitlines()
                         if line.strip() and not line.strip().startswith("#"))

    def _body(self):
        return self._commands(self._step(self._read(), self.STEP))

    def test_downloads_to_a_temp_not_the_lfs_owned_sources_dir(self):
        """The regression: curl -o straight into build-release/sources, which
        is lfs-owned, dies with curl (23) for the unprivileged runner."""
        body = self._body()
        assert 'TMP_TARBALL="$(mktemp)"' in body
        assert '-o "$TMP_TARBALL"' in body
        # Never write the curl output directly into the lfs-owned dir.
        assert '-o "$SRC_DIR/ProjectLookingGlass-main.tar.gz"' not in body

    def test_sudo_places_the_validated_archive_and_hands_it_to_lfs(self):
        body = self._body()
        assert 'sudo mkdir -p "$SRC_DIR"' in body
        assert 'sudo cp "$TMP_TARBALL" "$SRC_DIR/ProjectLookingGlass-main.tar.gz"' in body
        assert 'sudo chown lfs:lfs "$SRC_DIR/ProjectLookingGlass-main.tar.gz"' in body
        # The temp must be placed before the final cleanup removes it
        # (rindex: the error branches also rm the temp, earlier).
        assert body.index("sudo cp") < body.rindex('rm -f "$TMP_TARBALL"')

    def test_validates_http_status_and_gzip_before_staging(self):
        """Fail fast and legibly: an auth/scope regression must print the API's
        HTTP code, and a non-gzip body must be rejected before it is staged."""
        body = self._body()
        assert "-w '%{http_code}'" in body
        assert '[ "$HTTP_CODE" != "200" ]' in body
        assert 'gzip -t "$TMP_TARBALL"' in body

    def test_guards_on_an_unset_token_secret(self):
        body = self._body()
        assert 'PLG_TOKEN: ${{ secrets.PLG_SOURCE_TOKEN }}' in self._step(
            self._read(), self.STEP)
        assert '[ -z "$PLG_TOKEN" ]' in body

    def test_runs_before_any_builder_invocation(self):
        """The archive must be staged before builder.py's SourceDownloader
        checks for it, or the 404 path is taken again."""
        workflow = self._read()
        step_pos = workflow.index(f"- name: {self.STEP}")
        build_pos = workflow.index("sudo -u lfs python3 builder.py")
        assert step_pos < build_pos


class TestLg3dUefiConfigPatch:
    """Guardrails for the `Enable UEFI support for lg3d profile` step.

    The step rewrites /tmp/lfs-build/config/build.conf, and the `Prepare lfs
    build directory` step just before it ends with `sudo chown -R lfs:lfs
    /tmp/lfs-build`, so build.conf is lfs-owned mode 0644 while this step runs
    as the runner -- which therefore holds only the 'other' read bit.  Nightly
    #85 tried to fix that with `sudo chmod u+w config/build.conf`, which
    grants write to the *owner*, who already had it: the effective mode stayed
    0644 and Nightly #86 died with the identical
    `PermissionError: [Errno 13] Permission denied: 'config/build.conf'` on the
    open('w').  The patch must be done with the privilege that actually owns
    the write, and the file must end up back in lfs's hands: the build runs
    as `sudo -u lfs python3 builder.py`.  LFSConfig.set() has been in-memory
    only since the arm64 preset leak was fixed, so that hand-back is now
    ownership hygiene for whoever patches the file next rather than the
    write permission Nightly #86 was missing.
    """

    WORKFLOW = "looking-glass.yml"
    STEP = "Enable UEFI support for lg3d profile"

    def _read(self):
        return Path(f".github/workflows/{self.WORKFLOW}").read_text()

    def _step(self):
        workflow = self._read()
        marker = f"- name: {self.STEP}\n"
        assert marker in workflow, f"step {self.STEP!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    def _body(self):
        return "\n".join(line for line in self._step().splitlines()
                         if line.strip() and not line.strip().startswith("#"))

    def test_the_write_is_done_with_privilege(self):
        """The regression: an unprivileged open('w') against an lfs-owned
        file.  chmod cannot grant the runner access to someone else's file."""
        body = self._body()
        assert 'sudo python3 -c "' in body
        assert "open('config/build.conf', 'w')" in body

    def test_the_owner_only_chmod_no_op_is_gone(self):
        """`chmod u+w` on a 0644 file changes nothing, so it must not come
        back as a permission fix; nor may the file be made world-writable to
        work around it."""
        body = self._body()
        assert "chmod" not in body

    def test_build_conf_is_handed_back_to_lfs_after_the_patch(self):
        """Root writing the file leaves it root-owned; the build user must own
        it again.  builder.py no longer saves config mid-build, so this is
        ownership hygiene rather than the one-stage-later PermissionError."""
        body = self._body()
        chown = "sudo chown lfs:lfs config/build.conf"
        assert chown in body
        assert body.index("json.dump(config, f, indent=2)") < body.index(chown)

    def test_the_patched_keys_are_the_ones_the_bootloader_stage_reads(self):
        """A patched key nobody consumes would silently leave UEFI off, so
        the workflow and final/13 have to stay coupled."""
        body = self._body()
        assert "config['bootloader']['uefi_support'] = True" in body
        assert "config['bootloader']['esp_size_mb'] = 512" in body
        stage = Path("final/13-create-bootloader.sh").read_text()
        assert 'LFS_CONFIG_BOOTLOADER_UEFI_SUPPORT' in stage

    def test_a_malformed_patch_still_fails_the_step(self):
        body = self._body()
        assert "python3 -m json.tool config/build.conf > /dev/null" in body

    def test_runs_before_the_unprivileged_builder_invocation(self):
        workflow = self._read()
        step_pos = workflow.index(f"- name: {self.STEP}")
        build_pos = workflow.index("sudo -u lfs python3 builder.py")
        assert step_pos < build_pos


class TestLg3dBaseCacheMountpoints:
    """Guardrails for the base-prefix-cache restore in looking-glass.yml.

    build-base-cache.yml tars the prefix with `--exclude=./dev`,
    `--exclude=./proc`, `--exclude=./sys` and `--exclude=./run` because those
    are runtime mounts, not on-disk content.  A resumed build therefore
    restores a rootfs with no virtual-filesystem mountpoints, and the first
    chroot stage -- build-kernel -- runs `mount --bind /dev "$LFS"/dev 2>/dev/null
    || true` onto a directory that does not exist; the bind fails, the `|| true`
    swallows it, and the kernel chroot comes up without /dev/null so
    `make olddefconfig` reports `C compiler 'gcc' not found` (Nightly #90, both
    legs).  The restore step must recreate the empty mountpoints before the
    build resumes.
    """

    WORKFLOW = "looking-glass.yml"
    STEP = "Restore base prefix cache"

    def _read(self):
        return Path(f".github/workflows/{self.WORKFLOW}").read_text()

    def _step(self):
        workflow = self._read()
        marker = f"- name: {self.STEP}\n"
        assert marker in workflow, f"step {self.STEP!r} not found"
        start = workflow.index(marker)
        end = workflow.find("\n      - name: ", start + len(marker))
        return workflow[start:] if end == -1 else workflow[start:end]

    def _body(self):
        return "\n".join(line for line in self._step().splitlines()
                         if line.strip() and not line.strip().startswith("#"))

    def test_restore_recreates_the_virtual_fs_mountpoints(self):
        """The regression: a restored rootfs with no /dev, /proc, /sys or /run.
        Every chroot stage after the restore bind-mounts onto these, so all
        four must exist as empty directories before the build resumes."""
        body = self._body()
        for mountpoint in ("dev/pts", "dev/shm", "proc", "sys", "run/lock"):
            assert f"build-release/{mountpoint}" in body, mountpoint

    def test_mountpoints_are_created_privileged(self):
        """The restore runs as the runner but the rootfs is root/lfs-owned, so
        the mkdir must be privileged to succeed."""
        body = self._body()
        assert "sudo mkdir -p" in body

    def test_mountpoints_are_created_only_on_a_verified_cache_hit(self):
        """The mkdir sits inside the successful-extraction branch (before
        HIT=true), so a cache miss still builds from scratch and creates its
        own /dev via lfs-basic."""
        body = self._body()
        assert body.index("build-release/dev/pts") < body.index("HIT=true")

    def test_mountpoints_are_created_before_the_build_resumes(self):
        """The recreate must precede the builder.py resume-from-build-kernel
        invocation, or build-kernel chroots into the /dev-less rootfs again."""
        workflow = self._read()
        restore_pos = workflow.index(f"- name: {self.STEP}")
        build_pos = workflow.index(
            'RESUME_ARGS="--resume-from $BASE_CACHE_RESUME_STAGE"')
        assert restore_pos < build_pos


class TestLg3dCacheIsOptional:
    """Guardrails for the lg3d cache policy: an optimisation, never a dependency.

    lg3d restores the rootfs prefix build-base-cache.yml publishes and resumes
    at build-kernel.  When base-cache-latest does not carry this commit's key,
    the leg has to build from scratch - downloading every source itself - and
    still ship an ISO.  Nothing here may wait for the producer or start it.

    Both directions are measured.  Nightly #102: the producer ran 20:39-00:50
    (all times local, America/New_York; the API speaks UTC, five hours ahead)
    while the restore looked for its assets at 22:06, both legs rebuilt 2h38m of
    cached stages, the systemd leg took 4h20m of wall clock and the sysvinit leg
    was killed by its own budget having written no ISO.  An `ensure-base-cache`
    handshake job was added against that, and it went the wrong way: measured on
    run 46174209722, build-base-cache.yml took a workflow_dispatch 22 seconds
    after the lg3d run started, so a release pipeline was reaching out to
    dispatch another pipeline and then spending its budget waiting for it.  The
    job is gone; what is left is a miss that costs time and never an image.

    Every assertion below pins one way that miss could turn back into a failure.
    The two behavioural ones execute the committed restore step under `bash -e'
    - the shell the runner really uses - against a stubbed `gh', which is the
    same proof style as TestCachedPrefixBootReadinessGuardrails.
    """

    WORKFLOW = "looking-glass.yml"

    def _read(self, name=WORKFLOW):
        return Path(f".github/workflows/{name}").read_text()

    @staticmethod
    def _code(text):
        """Drop comment lines, so an absence assertion is not tripped by the
        comment that explains what was removed (this file's own style)."""
        return "\n".join(line for line in text.splitlines()
                         if not line.lstrip().startswith("#"))

    def _step_run(self, name, workflow=None):
        """One step's committed `run:' body, from the first line after it."""
        workflow = workflow or self._read()
        step = workflow.split(f"      - name: {name}\n")[1]
        step = step.split("\n      - name: ")[0]
        return step[step.index("run: |\n") + len("run: |\n"):]

    def _key_tokens(self, workflow, occurrence=0):
        """The path list one `git ls-tree -r HEAD --' hashes, as tokens.

        The list spans backslash-continued lines, so it is read as tokens and
        compared token by token; it stops at the first thing that ends it (the
        '| sha256sum' pipe or a '$( )' closing paren).
        """
        starts = [m.start() for m in
                  re.finditer(r"git ls-tree -r HEAD --", workflow)]
        assert starts, "no key computation found"
        head = workflow[starts[occurrence] + len("git ls-tree -r HEAD --"):]
        cut = head.find("| sha256sum")
        close = head.find(")")
        ends = [i for i in (cut, close) if i != -1]
        body = head[:min(ends)] if ends else head
        return body.replace(chr(92), " ").split()

    def _run_restore_step(self, tmp_path, gh_body, git_body=None):
        """Play the committed restore step with `gh' stubbed, under `bash -e'.

        The runner evaluates every `run:' block as `bash -e {0}', so the only
        shell semantics that decide whether a miss costs the ISO are the ones a
        bare `bash -e' gives.  The step's two absolute scratch paths are
        retargeted into tmp_path and `sudo' becomes a passthrough, so nothing
        here needs privileges or touches a real /tmp.
        """
        shim = tmp_path / "bin"
        shim.mkdir()
        stubs = [("gh", gh_body), ('sudo', 'exec "$@"')]
        if git_body is not None:
            stubs.append(("git", git_body))
        for tool, body in stubs:
            stub = shim / tool
            stub.write_text(f"#!/bin/bash\n{body}\n")
            stub.chmod(0o755)
        script = tmp_path / "restore-step.sh"
        script.write_text(
            self._step_run("Restore base prefix cache")
            .replace("${{ matrix.init }}", "sysvinit")
            .replace("${{ matrix.arch }}", "x86_64")
            .replace("${{ github.repository }}", "owner/repo")
            .replace("/tmp/base-cache", str(tmp_path / "base-cache"))
            .replace("/tmp/lfs-build", str(tmp_path / "build")))
        out = tmp_path / "github_output"
        wrapper = tmp_path / "run-step.sh"
        wrapper.write_text(
            '#!/bin/bash\n'
            f'export PATH="{shim}:$PATH"\n'
            f'export GITHUB_OUTPUT="{out}"\n'
            f'exec bash -e "{script}"\n')
        done = subprocess.run(["bash", str(wrapper)],
                              capture_output=True, text=True)
        return done, out.read_text() if out.exists() else ""

    def test_the_workflow_has_no_cache_handshake_job(self):
        """No waiting, and no dispatching: the machinery must not be present.

        `gh workflow run' is the load-bearing line - it is how an ISO release
        came to start a second workflow - and `actions: write' is the permission
        that call needs, so a handshake restored without it would fail quietly
        rather than loudly.  The polling loop's own vocabulary is pinned absent
        too, because a wait that cannot be named is a wait nobody can remove.
        """
        workflow = self._code(self._read())
        assert "ensure-base-cache" not in workflow
        assert "gh workflow run" not in workflow
        assert "gh run list" not in workflow
        assert "actions: write" not in workflow
        assert "DEADLINE_MIN" not in workflow

    def test_the_build_needs_only_the_change_probe(self):
        """The one dependency is the job that decides whether to run at all.

        A second entry in `needs:' is how a cache check gets to gate an ISO,
        and `needs: [check_changes, ensure-base-cache]' is precisely what the
        handshake grew before it was removed.
        """
        workflow = self._read()
        build = workflow[workflow.index("  build-profiles:\n"):]
        header = build.split("\n      - name:")[0]
        assert re.search(r"^    needs: check_changes$", header, re.M), header
        assert "needs: [" not in header, header

    def test_the_build_runs_however_the_other_jobs_go(self):
        """`!cancelled() && !failure()' keeps the leg alive when anything else
        in the run is red or stopped; a needs-only wiring skips the ISO with it.
        """
        workflow = self._read()
        build = workflow[workflow.index("  build-profiles:\n"):]
        guard = next(line for line in build.splitlines()
                     if line.strip().startswith("if: needs.check_changes"))
        assert "!cancelled()" in guard and "!failure()" in guard, guard

    def test_the_job_budget_fits_a_from_scratch_leg(self):
        """360 is the ceiling the platform allows, and it is what a miss needs.

        Measured on this workflow, timestamps as the API answers them (UTC): a
        HIT leg is 1h42m - runs 46219558886 (03:16:25Z -> 04:58:24Z) and
        46196889661 (22:29:53Z -> 00:12:41Z).  A MISS adds the whole prefix
        rebuild - 2h38m of stages - so about 4h20m, which is the wall clock
        nightly #102's systemd leg actually took.  The 330 this job used to carry
        left 70 minutes of slack for that path, and #102's sysvinit leg was
        killed at exactly 330 having written no ISO.
        """
        workflow = self._read()
        build = workflow[workflow.index("  build-profiles:\n"):]
        budget = int(re.search(r"timeout-minutes: (\d+)", build).group(1))
        assert budget == 360, budget
        assert "timeout-minutes: 480" not in workflow

    def _require_git(self):
        """The step derives its key from the tree, so it needs a checkout."""
        probe = subprocess.run(
            ["git", "ls-tree", "-r", "HEAD", "--", "VERSION"],
            capture_output=True, text=True)
        if probe.returncode != 0:
            pytest.skip("the cache key is computed from a git tree")

    def test_a_missing_prefix_cache_reports_a_miss_and_survives(self, tmp_path):
        """The committed step, under `bash -e', against a release that lacks the
        asset: exit 0 and hit=false, the two facts the build step reads.
        """
        self._require_git()
        done, out = self._run_restore_step(tmp_path, "exit 1")
        assert done.returncode == 0, \
            f"an unavailable cache killed the step: {done.stderr}"
        assert "No base cache published for base-sysvinit-x86_64-" in done.stdout
        assert "Base prefix cache hit: false" in done.stdout
        assert "hit=false" in out, out
        # Nothing was unpacked over the tree the build is about to create.
        assert not (tmp_path / "build").exists()

    def test_a_corrupt_prefix_cache_reports_a_miss_and_survives(self, tmp_path):
        """Bytes that fail their own digest are a miss, not a half-extracted
        prefix that the build then boots.
        """
        self._require_git()
        corrupt = (
            'while [ "$#" -gt 0 ]; do\n'
            '  if [ "$1" = "--pattern" ]; then\n'
            '    shift\n'
            '    case "$1" in\n'
            '      *.sha256)\n'
            '        prefix="${1%.sha256}"\n'
            '        printf "payload\\n" > "$prefix.tar.zst.part-00"\n'
            '        printf "deadbeef  %s.tar.zst.part-00\\n" "$prefix" '
            '> "$1" ;;\n'
            '    esac\n'
            '  fi\n'
            '  shift\n'
            'done\n'
            'exit 0')
        done, out = self._run_restore_step(tmp_path, corrupt)
        assert done.returncode == 0, \
            f"a bad digest killed the step: {done.stderr}"
        assert "Base cache checksum mismatch - building from scratch" \
            in done.stdout, done.stdout
        assert "hit=false" in out, out
        assert not (tmp_path / "build").exists()

    def test_the_build_resumes_only_on_a_reported_hit(self):
        """The policy in two lines: RESUME_ARGS is empty unless the restore
        step itself reported a hit, so a miss runs the full stage list and
        downloads every source instead of resuming into a tree that is not there.
        """
        build = self._step_run(
            "Build release profile ${{ matrix.profile }} / "
            "${{ matrix.init }} / ${{ matrix.arch }}")
        assert 'RESUME_ARGS=""' in build
        assert 'if [ "${{ steps.base_cache.outputs.hit }}" == "true" ]; '\
            'then' in build
        assert build.index('RESUME_ARGS=""') < build.index(
            'RESUME_ARGS="--resume-from $BASE_CACHE_RESUME_STAGE"')
        assert "Base cache miss" in build, "the miss is not said out loud"

    def test_a_package_cache_miss_downloads_fresh(self):
        """The other tier obeys the same rule, and it is the visible one: no
        packages-cache-latest release means the sources get downloaded by the
        build, never a red step or an empty directory handed to the stage.
        """
        workflow = self._read()
        restore = self._step_run("Restore package cache from release")
        assert "No cache release found" in restore
        assert "No cached packages found, will download during build" in restore
        marker = "      - name: Restore package cache from release\n"
        step = workflow.split(marker)[1].split("\n      - name: ")[0]
        assert "continue-on-error: true" in step, "the restore can still abort"
        status = self._step_run("Check cache status")
        assert "hit=false" in status
        assert "Will download packages during build" in status

    def test_the_build_checks_out_the_tree_the_key_hashes(self):
        """The key is a digest of content, and base-cache-latest is published
        from main; a leg that checks out the event SHA can ask for a prefix that
        was never built.  Measured the other way round on nightly #102.
        """
        workflow = self._read()
        build = workflow.split("  build-profiles:\n")[1]
        checkout = build.split("steps:")[1].split("- name:")[0]
        mapped = [line.strip() for line in checkout.splitlines()
                  if line.strip() in ("ref: main", "ref: ${{ github.ref }}")]
        assert mapped == ["ref: main"], checkout

    def test_the_producer_still_runs_on_its_own_clock(self):
        """Dropping the handshake is only safe while the producer publishes on a
        schedule of its own, or every leg would miss forever.
        """
        publisher = self._read("build-base-cache.yml")
        assert "schedule:" in publisher
        assert re.search(r"-\s+cron:", publisher), "no timed producer"
        assert "tag_name: base-cache-latest" in publisher

    def test_all_key_lists_are_the_same_list(self):
        """Drift between the publisher, the lg3d restore and nightly is a
        permanent silent miss: the leg rebuilds the prefix every night, and
        nothing in the log looks wrong while it does.
        """
        lg3d = self._read()
        nightly = self._read("nightly.yml")
        publisher = self._read("build-base-cache.yml")
        copies = {
            "lg3d restore": self._key_tokens(lg3d, 0),
            "nightly restore": self._key_tokens(nightly, 0),
            "publisher": self._key_tokens(publisher, 0),
        }
        assert len([m for m in re.finditer(r"git ls-tree -r HEAD --", lg3d)]) \
            == 1, "looking-glass.yml grew a second key computation to drift"
        for name, tokens in copies.items():
            assert tokens, name
            assert tokens == copies["publisher"], (
                f"{name} hashes a different input list than the publisher: "
                f"{set(tokens) ^ set(copies['publisher'])}")

    def test_the_step_derives_the_publishers_digest(self, tmp_path):
        """Run the step and read the prefix it asked for, then compute the
        digest the documented way and require the two to agree.

        The list being equal is not enough - ordering, the backslash
        continuations and the `cut -c1-12' all reach the value - so this
        measures the committed step rather than arguing about it.
        """
        self._require_git()
        done, _out = self._run_restore_step(tmp_path, "exit 1")
        assert done.returncode == 0, done.stderr
        asked = re.search(r"Looking for (base-\S+) in base-cache-latest",
                          done.stdout)
        assert asked, done.stdout
        paths = self._key_tokens(self._read(), 0)
        direct = subprocess.run(
            f"git ls-tree -r HEAD -- {' '.join(paths)} "
            "| sha256sum | cut -c1-12",
            shell=True, capture_output=True, text=True, check=True).stdout.strip()
        assert asked.group(1) == f"base-sysvinit-x86_64-{direct}", (
            asked.group(1), direct)

    def test_a_failing_key_computation_cannot_abort_the_step(self, tmp_path):
        """The key line is a command substitution under `bash -e', so a git
        that cannot answer used to be a failed step and a lost ISO.

        Measured here: without the `|| BASE_KEY=""' guard the same stub makes
        the step exit 1 and write no output at all, which is the worst shape of
        this bug - the leg dies before it can say why.
        """
        self._require_git()
        done, out = self._run_restore_step(tmp_path, "exit 1", git_body="exit 1")
        assert done.returncode == 0, (
            "a key that cannot be computed must still fall through to a miss: "
            f"{done.stderr}")
        assert "hit=false" in out, out
        assert "No base cache published for base-sysvinit-x86_64-" in done.stdout

    def test_a_miss_says_why_in_the_step_log(self):
        """A leg that rebuilds the prefix has to name the reason in its own log;
        re-deriving it from the workflow afterwards is how #102 got diagnosed as
        a cache-key bug when it was a timing one.  The old step also printed the
        handshake's status, and that wiring is gone with the job.
        """
        workflow = self._read()
        restore = self._step_run("Restore base prefix cache")
        for reason in ("No base cache published for", "Base cache checksum "
                       "mismatch - building from scratch",
                       "Base cache extraction failed - building from scratch"):
            assert reason in restore, reason
        assert "needs.ensure-base-cache" not in workflow
        assert workflow.index("      - name: Restore base prefix cache\n") \
            < workflow.index("      - name: Build release profile")

    def test_the_disk_image_step_only_runs_on_a_hit(self):
        """Recreating the image repairs something a cached prefix does not carry.

        On a miss the normal stage list builds it, so this step must not run -
        letting it run would put a second way to fail the leg onto the path that
        is supposed to be the safe one.
        """
        workflow = self._read()
        step = workflow[workflow.index(
            "      - name: Recreate disk image after cache restore\n"):]
        gate = next(line.strip() for line in step.splitlines()
                    if line.strip().startswith("if:"))
        assert gate == "if: steps.base_cache.outputs.hit == 'true'", gate
        assert workflow.index(
            "      - name: Recreate disk image after cache restore\n") \
            < workflow.index("      - name: Build release profile")
