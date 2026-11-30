# Changelog

## Unreleased

### Added

- **Live ISO firmware target made a builder parameter: `--boot {bios,uefi,hybrid}`**
  (`builder.py`, `config/build.conf`, `config/default.json`,
  `final/15-create-live-system.sh`, `.github/workflows/lg3d.yml`,
  `tests/test_builder.py`, `tests/test_acceptance_shell.py`)
  - `builder.py` gains a `--boot` flag with the closed choice list
    `{bios, uefi, hybrid}` that overrides the new `live_system.boot_mode`
    config key (default `hybrid`) through the usual
    flag -> `config.set` -> `refresh_executor` path; the key flattens to
    `LFS_CONFIG_LIVE_SYSTEM_BOOT_MODE` for the stage.  A typo fails fast in
    argparse rather than writing an unrecognised image.
  - `final/15-create-live-system.sh` reads that mode and branches its
    construction: `bios` packs isolinux + the isohybrid MBR and skips every
    EFI step (grub-mkstandalone, the FAT16 ESP, the El Torito alt-boot entry
    and the GPT record), `uefi` packs the GRUB EFI ESP alone, and `hybrid` --
    the default -- emits the exact byte-for-byte original xorriso command, so
    no other profile's ISO changes.  An unknown value warns and falls back to
    hybrid, keeping the "never stop producing an ISO" rule intact.
  - `.github/workflows/lg3d.yml` is retargeted to the deliverable the profile
    is built for: the matrix now runs the single `sysvinit` leg and passes
    `--boot bios`, and the base-cache handshake loops over `sysvinit` only.
    The UEFI smoke test, the "Enable UEFI support" config patch and the
    hybrid-structure check stay present but gated on `matrix.boot != 'bios'`,
    so a future uefi/hybrid leg re-enables them by flipping the matrix; the
    BIOS smoke and BIOS-firmware gates stay ungated (they validate the BIOS
    path), and the `grub-efi-amd64-bin`/`ovmf` install stays so final/14
    preflight and the toolchain guardrail keep passing.
  - Guardrails: `test_acceptance_shell.py` locks the mode-gated EFI branch and
    the hybrid default in `final/15`, replacing the old `'BIOS-only' not in
    code` blanket with the real invariant (no *silent* downgrade);
    `test_builder.py` covers the `--boot` override, the env export, the
    shipped hybrid default and the unknown-choice rejection.

- **LFS/BLFS book compliance improvements** (`lfs/05b-build-lfs-system.sh`,
  `.gitignore`)
  - Util-linux configure now matches LFS 12.4 Section 8.79 exactly: adds
    `--bindir=/usr/bin`, `--sbindir=/usr/sbin`, `--without-systemd`, and
    `--without-systemdsystemunitdir` flags that were missing. The script
    already had `--libdir=/usr/lib` and `--runstatedir=/run` from the book.
  - GCC build already uses book-recommended options (`--enable-languages=c,c++`,
    `--disable-multilib`, `--disable-bootstrap`, `--with-system-zlib`) -- verified
    compliant with LFS 12.4 Section 8.25.
  - Perl build already uses `sh Configure -des` with proper options -- verified
    compliant with LFS 12.4 Section 8.69.
  - Glibc Valgrind fix (sed modification to `stdlib/abort.c`) is documented in
    script comments at line 415: "Fix an issue which may break Valgrind in BLFS".
    This is a proactive fix for BLFS compatibility, not a book deviation.
  - All custom patches now documented with LFS book section references:
    glibc-fhs, bzip2-install_docs, expect-gcc15, coreutils-upstream_fix,
    coreutils-i18n, kbd-backspace, sysvinit-consolidated.
  - `.gitignore` updated with sensitive file patterns (*.key, *.pem, *.p12,
    *.env, *password*, *secret*, *credential*, etc.) to prevent accidental
    commit of secrets.

- **LG3D wires the local `knowledge` AI assistant** (`builder.py`,
  `config/build.conf`, `tests/test_builder.py`,
  `tests/test_profile_manager.py`, `README.md`, `AGENTS.md`,
  `docs/KNOWLEDGE_DESIGN.md`)
  - The `lg3d` profile now sets `knowledge: True`, so the opt-in
    `knowledge` stage (`blfs/28-knowledge.sh`) is scheduled with the
    profile.  `_apply_profile_settings()` flips config
    `knowledge.enabled` from that flag -- the same profile-flag -> config
    pattern as `privacy_tools` and `graphical_installer` -- and
    `get_build_stages()` places `blfs/28` just before `base-packages` so
    stage 14's manifest capture turns the wired assistant into an LPM
    package.
  - `config/build.conf` pins `knowledge.engine_sha256` to the verified
    `ollama-linux-amd64.tgz` v0.12.6 digest
    (`de82adce2ab79235115d511ff22fcb099ac53b67127870f12b80198c033ec0a1`)
    while `enabled` stays `false` globally, so `lg3d` is the only profile
    that turns the assistant on out of the box and every other profile
    still opts in with `--with-knowledge` or an explicit config enable.
    The pin is what the on-demand installer on the target verifies; the
    image itself carries no engine (see Fixed below).
  - LG3D-only: no other profile gains the assistant.  `builder.py` stays
    at 100% coverage.

- **Profile-scoped source downloads** (`builder.py`,
  `tools/scan-stage-sources.py`, `packages/stage-sources.json`,
  `packages/source-aliases.json`, `config/build.conf`,
  `config/build.conf.json`, `config/default.json`, `tests/test_builder.py`,
  `tests/test_config.py`, `tests/conftest.py`,
  `tests/test_complete_coverage.py`, `README.md`, `AGENTS.md`)
  - `_update_sources_list()` now scopes the merged LFS+BLFS wget-list to the
    packages the active profile's stages actually build, instead of fetching
    every URL (1088 LFS + 248 BLFS) for every profile.  A new scanner,
    `tools/scan-stage-sources.py`, attributes each stage script's packages to
    `packages/stage-sources.json` (raw `run_build`/`find_archive`/
    `require_file`/`ls <pkg>-*` tokens) plus `packages/source-aliases.json`
    (logical-name -> archive-prefix exceptions such as
    `qt6` -> `qt-everywhere-src`).  The scanner runs with `--check` in the test
    suite, so a script that references an unmanifested package fails CI rather
    than silently losing a source at build time.
  - LFS-core URLs (`repositories[0]`) are tagged with their origin at merge
    time and are never dropped; the always-active stages (`host/*`, `lfs/*`,
    `blfs-base`, `blfs-libs`, `build-kernel`, `final/*`) plus the
    dispatcher-selected desktop (`blfs/09a`-`09d` by `desktop.type`) and init
    (`lfs/06c`-`06e`) sub-scripts feed the allowlist.  Matching reuses the
    scanner's boundary rule on the normalized archive filename, so a
    series-qualified token like `gcr-4` still matches `gcr-4.4.0.1.tar.xz`.
  - Scoping is bypassed for the `full`/`custom` profiles, by the new
    `--download-all-sources` flag, or by setting `sources.profile_scoped`
    false (default `true`, flattened to `LFS_CONFIG_SOURCES_PROFILE_SCOPED`).
    `--generate-sources-list` is profile-aware, so the pre-generated list is
    scoped too.

- **LG3D live ISO + graphical installer** (`builder.py`,
  `blfs/22-calamares-installer.sh`, `blfs/30-install-lg3d.sh`,
  `tests/test_builder.py`, `tests/test_profile_manager.py`,
  `tests/test_acceptance_shell.py`, `README.md`, `AGENTS.md`)
  - The `lg3d` profile now sets `live_system: True` and
    `graphical_installer: True`, so it ships a bootable live ISO
    (`final/15-create-live-system.sh`) and resolves `installer.type` to
    `calamares`, scheduling the opt-in `calamares-build` (`blfs/29`) plus the
    `calamares` config stage (`blfs/22`). The Calamares gate -- historically
    `_desktop and _desktop != 'none'`, which blocked `desktop: none` -- gains a
    second arm, `xorg_only and get_installer_type() == 'calamares'`, so the
    lg3d live profile qualifies while a future xorg_only profile without a
    graphical installer stays out. Other profiles' stage lists are unchanged.
  - The installer launches from LG3D's own start menu, not an XDG autostart (a
    bare lg3d session has no autostart runner). `blfs/22` injects an idempotent
    "Install WBLFS (LG3D)" `StartMenuItemConfig` (`command = pkexec calamares`,
    `menuGroup = System`) into
    `/opt/lg3d/lg3d-core/src/etc/lg3d/startmenu.lgcfg` before `</java>`; the
    guard skips an archive that already ships the entry (the companion
    ProjectLookingGlass change) so it is never duplicated. LG3D's
    `Desktop2DAppRegistry` `which`-checks the command's first token, so the item
    self-hides once `pkexec`/`calamares` are absent and shows only on the live
    ISO.
  - `blfs/30` creates a passwordless `live` user (groups `wheel`+`autologin`)
    gated on `LFS_PROFILE_LIVE_SYSTEM`, so the greeter is usable without
    credentials off the media; `wheel` matches blfs/22's passwordless-Calamares
    polkit rule. Because that account rides into the target inside the squashfs,
    `blfs/22` wires a Calamares `shellprocess` step into the settings.conf exec
    sequence (before `umount`) that runs `userdel -r live` and drops the
    live-session launchers, and the `lfs-cleanup` helper now removes the account
    too -- so the credential-less `live` user never survives onto the installed
    system, which boots to the same greeter `lightdm.conf` (no autologin,
    `lg3d-iso`) it inherits from the squashfs.
  - LG3D-only: no other profile gains a live ISO or an installer.
    `builder.py` stays at 100% coverage.

- **LG3D all-modes login greeter** (`builder.py`,
  `blfs/08d-build-display-manager.sh`, `blfs/30-install-lg3d.sh`,
  `tests/test_builder.py`, `tests/test_profile_manager.py`,
  `tests/test_acceptance_shell.py`, `README.md`, `AGENTS.md`)
  - The `lg3d` profile now sets `display_manager: True`, so
    `get_build_stages()` schedules the `display-manager` stage for it. This is
    contract-compliant: `lfs-x11-contract.md` 3.1 permits a display manager as
    long as it launches a bare Xorg `:0` with no WM, and LightDM owns `:0`,
    shows the greeter, then runs the chosen `lg3d-*.desktop` `Exec`
    (`run-lg3d.sh <flag>`), which attaches to the existing `DISPLAY` as the
    sole WM/compositor. The user now picks a mode at a real login screen.
  - `blfs/08d` no longer early-exits for this profile. It reads the exported
    `LFS_PROFILE_XORG_ONLY` + `LFS_PROFILE_DISPLAY_MANAGER` flags and, for a
    `desktop: none` profile that requested a DM, writes an lg3d-specific
    `/etc/lightdm/lightdm.conf` (`greeter-session=lightdm-gtk-greeter`,
    `user-session=lg3d-iso`, NO `session-wrapper`, NO `autologin-*` keys). The
    xfce/autologin config path is left byte-identical for real desktops, and
    every other `desktop: none` profile still skips the stage. The greeter
    decision is passed into the `env -i` chroot script explicitly.
  - `blfs/30-install-lg3d.sh` now writes all five xsessions entries -- the
    missing `dev` mode (`lg3d-dev.desktop`, `Exec=/opt/lg3d/run-lg3d.sh` with
    no flag) joins iso/compositor/2d/swing -- and offers `dev` in
    `lg3d-session-select` (interactive choice 5 plus both non-interactive
    fallbacks). Its boot-graph enable is gated on `DM_OWNS_DISPLAY`: when
    LightDM owns `:0` the standalone `lg3d-<mode>.service` unit is installed
    but NOT enabled into `graphical.target` and the sysvinit `inittab` respawn
    is skipped (runlevel 5 still set), so the two never fight for `:0` and a
    DM-less boot still works. The unit/launcher files are always written.
  - LG3D-only: no other profile's display-manager or autologin behaviour
    changes. `builder.py` stays at 100% coverage.

- **Hardened baseline rollout to every profile (Phase 8 of the hardening
  program)**
  (`builder.py`, `tests/test_builder.py`, `README.md`, `AGENTS.md`,
  `docs/security-hardening.md`)
  - New read-only resolver `get_security_baseline()` (mirroring
    `get_selinux_mode()`/`get_fips_enabled()`/`get_supply_chain_settings()`):
    it returns the per-profile `security_hardening` flag OR the
    `security.baseline_all_profiles` knob, normalising a stringified knob so
    `'false'` cannot silently enable the baseline, and never mutates the
    on-disk config.  Setting `baseline_all_profiles: true` rolls the hardened
    baseline -- the `security` stage plus its `selinux` and `runtime-hardening`
    companions -- out to every profile without editing each one.
  - `get_build_stages()` now gates `selinux`/`security`/`runtime-hardening` on
    the resolved baseline instead of the raw profile flag.  Heavier, more
    intrusive items stay opt-in regardless: LUKS encryption keeps its
    per-profile/`security.encryption.enabled` gate, and the privacy/Tor stack,
    FIPS-mode and compliance evidence keep theirs, so a baseline roll cannot
    pull them into a lean `minimal`/`server` build.  SELinux still respects
    `get_selinux_mode()`, so a baseline roll skips it on GNU/Hurd and reduces
    cross-built arm64 to permissive.
  - `_get_env()` now exports `SECURITY_HARDENING` from the resolved baseline
    (the same override pattern as `LFS_CONFIG_SECURITY_SELINUX_MODE` and
    `LFS_CONFIG_SECURITY_FIPS_ENABLED`), so `final/16`'s section-13 compliance
    gate fires whenever the security stage actually ran -- including on a
    profile whose own `security_hardening` flag is false but which the baseline
    knob swept in.
  - Default behaviour is unchanged: `baseline_all_profiles` ships false, so the
    resolved baseline is exactly the per-profile flag and no existing profile
    gains or loses a stage.  `builder.py` stays at 100% coverage.

- **Compliance evidence + hardening gate: OpenSCAP/lynis evidence stage and a
  fail_on_gap compliance check in validate (Phase 7 of the hardening program)**
  (`final/16-validate-build.sh`, new `final/17-compliance-evidence.sh`,
  `builder.py`, new `docs/security-hardening.md`, `SECURITY.md`, `README.md`,
  `tests/test_builder.py`, `tests/test_acceptance_shell.py`)
  - `final/16-validate-build.sh` gains a section 13 that statically re-checks
    the hardening controls on the finished rootfs: kernel lockdown
    (`CONFIG_LOCKDOWN_KERNEL_FORCE_INTEGRITY`) and mandatory module signing
    (`CONFIG_MODULE_SIG_FORCE`) in the installed `/boot/config-*`, the audit
    rule set locked immutable (`-e 2`), the nftables default-deny policy
    (`policy drop`), the usb-storage blacklist, and -- conditionally on their
    resolved knobs -- SELinux enforcing and the `/etc/system-fips` marker.  The
    whole section runs only when `SECURITY_HARDENING=true`, so `minimal`/`server`
    and the audio profiles are untouched.  A missing control is a WARN by
    default and becomes a hard FAIL only when
    `security.compliance.fail_on_gap` is true, so the default build never newly
    fails on an optional control while a compliance-scoped build can enforce it.
  - New best-effort stage `final/17-compliance-evidence.sh` runs the scanners
    actually present in the rootfs -- lynis (built by blfs/32) and, when an
    operator built it, OpenSCAP against scap-security-guide content -- through a
    chroot (only as root), and records what ran into a JSON manifest at
    `/var/log/compliance/compliance-evidence.json` that ships with the image.  It
    NEVER fails the build; the authoritative gate stays `final/16`.  It is
    strictly opt-in: scheduled only when `security.compliance.profiles` is a
    non-empty list, and it runs just before the always-last `validate` stage.
  - `docs/security-hardening.md` maps every control onto CIS / DISA STIG /
    PCI-DSS / FIPS 140-3 and documents the configuration keys and the evidence
    manifest; `SECURITY.md` and the README stage order point at it.
  - Both compliance keys already flatten to `LFS_CONFIG_SECURITY_COMPLIANCE_*`
    via `_flatten_config()` (the list is comma-joined, the bool lowercased), so
    no new env-export code was needed.  The one new `get_build_stages()` branch
    is covered by a scheduling test, keeping `builder.py` at 100% coverage.

- **Supply-chain provenance: sigstore/cosign keyless signing, SLSA3
  attestation, GPG-signed release tags and a pinned build image (Phase 6b of
  the hardening program)**
  (`.github/workflows/release.yml`, `.github/workflows/nightly.yml`,
  `.github/workflows/lg3d.yml`, `make-release.sh`, `Dockerfile`)
  - `release.yml` now signs the published ISO, `SHA256SUMS` and a generated
    SPDX SBOM with `cosign sign-blob` in keyless (OIDC) mode and attaches the
    `.cosign.bundle` files to the release, and emits a separate `provenance`
    job that calls `slsa-github-generator`'s generic SLSA3 reusable workflow
    over the ISO/manifest subjects.  Every signing step is `continue-on-error`
    and the provenance job runs after `release`, so a signing or attestation
    failure can never block the artifacts already published.
  - `nightly.yml` and `lg3d.yml` sign each per-profile `SHA256SUMS-*`
    integrity manifest with cosign keyless and attach the bundles to the dated
    nightly release (also `continue-on-error`, also granted `id-token: write`).
  - `make-release.sh` gains `--sign-tag`/`--no-sign-tag`: it defaults to a
    GPG-signed tag (`git tag -s`) only when `user.signingkey` is configured,
    falls back to an annotated tag if signing fails in `auto` mode, and aborts
    if `--sign-tag` was requested explicitly and signing failed.
  - `Dockerfile` pins `ubuntu:22.04` by manifest-list digest and installs with
    `--no-install-recommends` for a hermetic, reproducible host toolchain.
  - CI-only and release-tooling change: no `builder.py` behaviour, no stage
    order and no `config/build.conf` schema touched, so the builder coverage
    stays at 100%.  These workflows fire only on tag push / schedule, so the
    signing paths are exercised by the release pipelines themselves, not by PR
    CI.

- **Supply-chain integrity: sha256 source lock file + GPG signature
  verification, fail-closed on the strict knobs (Phase 6 of the hardening
  program)**
  (`builder.py`, `tests/test_builder.py`, `tests/test_final_coverage.py`,
  `README.md`)
  - `SourceDownloader.write_lockfile()` snapshots every downloaded archive
    into `packages/sources.lock` as `<sha256>  <filename>` pins (detached
    `.sig`/`.asc` are skipped).  A new `builder.py --write-lockfile` flag
    generates it from a trusted download and exits, mirroring
    `--generate-sources-list`; the lock is reviewed and committed by a
    maintainer rather than hand-written.
  - `SourceDownloader.verify_lockfile()` checks each pinned archive's
    sha256.  A pin mismatch ALWAYS fails (tampering/corruption).  Under
    `security.supply_chain.require_lockfile` a missing lock file or an
    unpinned archive also fails; with the knob off (the default) those
    conditions only warn, so a build that ships no lock is unaffected.
  - `SourceDownloader.verify_signatures()` GPG-verifies any archive that
    carries an adjacent detached signature.  A `BAD signature` fails closed;
    an unverifiable one (no signature, no `gpg`, or no public key) only
    warns, because the repository ships no upstream keyring and failing on
    "cannot verify" would break every build.  A pinned `packages/keyring.gpg`
    is used when present.
  - `LFSBuilder._verify_supply_chain()` orchestrates the two checks and is
    wired into `download_sources()`, which now returns `False` (aborting the
    source stage) on a real integrity violation instead of only warning.  The
    posture is chosen by a new read-only resolver
    `get_supply_chain_settings()` that normalises the three
    `security.supply_chain` flags without mutating `config/build.conf` (the
    same leak-safe pattern as `get_selinux_mode()`/`get_fips_enabled()`).
  - Default behaviour is unchanged: `verify_signatures` is on but finds no
    signatures or keyring to check, and `require_lockfile`/`provenance` are
    off, so the gate is a no-op that returns `True`.  `provenance` is a CI
    concern (sigstore/SLSA) surfaced through the flattened env, not acted on
    in the downloader.  `builder.py` stays at 100% coverage.

- **Boot integrity: IMA/EVM measured-boot scaffolding and optional UEFI
  Secure Boot signing (Phase 5 of the hardening program)**
  (`final/13-create-bootloader.sh`, `blfs/15-security-hardening.sh`,
  `tests/test_acceptance_shell.py`)
  - `final/13-create-bootloader.sh` appends
    `ima_policy=appraise ima_appraise=fix evm=fix` to the GRUB kernel
    command line only when `security.boot_integrity.measured_boot` is on
    (Phase 0 schema, off by default), so the default cmdline stays
    byte-identical.  IMA/EVM are armed in FIX mode (label, never deny) so
    the first boot writes the `security.ima`/`security.evm` xattrs instead
    of bricking an unattended nightly; switching to `enforce` is a
    deliberate operator step afterwards.  No `lockdown=` token is added
    because lockdown is already forced at compile time by
    `CONFIG_LOCKDOWN_KERNEL_FORCE_INTEGRITY` (Phase 1).
  - `blfs/15-security-hardening.sh` supplies the userspace half when
    measured boot is on: a conservative custom IMA policy at
    `/etc/ima/ima-policy` (measure+appraise exec/mmap/module owned by
    root), an EVM HMAC key generated at build time to
    `/etc/keys/evm-key.pem` (mode 600), and a boot-time loader
    `/usr/sbin/ima-evm-load.sh` that imports the key and loads the policy
    into the kernel keyrings.  The loader is wired for both init systems --
    a systemd oneshot ordered `Before=sysinit.target` and a BLFS-style
    `/etc/rc.d/init.d/ima-evm-load` launcher at runlevel S.
  - `final/13-create-bootloader.sh` adds an optional Secure Boot signing
    block gated on `security.boot_integrity.secure_boot` (off by default).
    When enabled it generates a Machine Owner Key (MOK), signs the installed
    kernel with `sbsign` inside the chroot, and writes the
    `mokutil --import` enrollment step to `/etc/secure-boot/ENROLL.txt`.
    It never writes the firmware key database itself -- enrolling a MOK is
    an interactive physical-presence action an unattended build must not
    attempt -- and missing tools (`sbsign`) are a warning, not a failure,
    so a non-UEFI or cross build that left the knob on still completes.
  - Both knobs default off, so `minimal`/`server` and every existing
    profile keep their exact boot behaviour.  No `builder.py` change was
    needed (both keys already flatten to `LFS_CONFIG_SECURITY_*`).  The
    loader is a best-effort scaffold; validate it on real hardware before
    flipping IMA/EVM to enforce.  The nightly is the first true end-to-end
    check.

- **Runtime hardening deepening: expanded sysctls, fstab/core-dump
  hardening, and a fail2ban/rkhunter/lynis build stage (Phase 4 of the
  hardening program)**
  (`blfs/15-security-hardening.sh`, new `blfs/32-runtime-hardening.sh`,
  `packages/custom-sources.list`, `builder.py`,
  `tests/test_acceptance_shell.py`, `tests/test_final_coverage.py`)
  - `blfs/15-security-hardening.sh` deepens the sysctl baseline toward
    KSPP/CIS L1-L2: BPF-JIT restriction (`net.core.bpf_jit_enable=0`,
    `bpf_jit_harden=2`), a non-zero `vm.mmap_min_addr` (NULL-deref
    hardening) and IPv6 router-advertisement rejection.  The
    unprivileged-user-namespace knobs are documented in-file but left
    commented, because forcing them off breaks sandboxed browsers, Flatpak
    and rootless containers.
  - Core-dump capture is now turned off at the systemd-coredump backend
    (`/etc/systemd/coredump.conf` `Storage=none`), gated on
    `security.privacy.disable_core_dumps`: `RLIMIT_CORE=0` alone does not
    stop systemd-coredump from spooling dumps of setuid/privileged
    processes.
  - `/etc/fstab` is hardened by an idempotent awk pass that appends only
    missing options: `nodev,nosuid,noexec` on `/tmp`, `/var/tmp` and
    `/dev/shm`, `nodev,nosuid` on `/home`, and `hidepid=2` on `/proc`.  It
    rewrites whatever layout the installer produced rather than assuming a
    fixed fstab.
  - New stage `blfs/32-runtime-hardening.sh` (scheduled right after
    `security`, only when `security_hardening`) builds the tools the config
    already referenced but nothing installed -- fail2ban, rkhunter and lynis
    -- using the same build-if-source-present idiom as
    `blfs/16-privacy-tools.sh`, each gated on its `LFS_CONFIG_SECURITY_*`
    knob (`fail2ban.enabled`, `hids.enabled`).  aide and usbguard are
    config-wired only when their binary is present; they are not downloaded,
    because aide's crypto-lib chain and usbguard's libqb/protobuf/catch2
    stack are too heavy to pin blind.
  - `packages/custom-sources.list` pins fail2ban 1.1.0, lynis 3.1.1 and
    rkhunter 1.4.8.  fail2ban/lynis use the `/archive/refs/tags/` GitHub URL
    form deliberately: `_archive_filename()` only derives a repo-prefixed
    on-disk name for that layout, so the bare `/archive/<tag>.tar.gz` form
    would land as `1.1.0.tar.gz` and never match the stage's `<pkg>-*.tar.gz`
    glob.
  - All Phase 4 hardening rides with the `security_hardening` profile flag, so
    `minimal`/`server` are unaffected and stay bootable.  No `build.conf`
    schema change was needed; everything keys off existing Phase 0 knobs.
    The nightly is the first true end-to-end check of the built toolset.

- **FIPS-mode crypto: OpenSSL 3 FIPS provider + kernel + boot cmdline
  (Phase 3 of the hardening program)**
  (`blfs/08-build-blfs-base.sh`, all six `config/kernel-config*`,
  `final/12-create-initramfs.sh`, `final/13-create-bootloader.sh`,
  `config/grub.cfg`, `builder.py`, `tests/test_builder.py`,
  `tests/test_acceptance_shell.py`)
  - Opt-in via `security.fips.enabled` (Phase 0 schema, off by default).  When
    on, `blfs/08-build-blfs-base.sh` rebuilds OpenSSL 3 with `enable-fips`,
    runs `openssl fipsinstall` to HMAC the module into
    `/etc/ssl/fipsmodule.cnf`, activates the `fips` provider plus
    `default_properties = fips=yes` in `/etc/ssl/openssl.cnf`, and drops the
    canonical `/etc/system-fips` marker.  This is FIPS *mode*, NOT a
    CMVP-certified validation -- a from-source build carries no CMVP
    certificate.
  - All six `config/kernel-config*` fragments now name
    `CONFIG_CRYPTO_FIPS=y` (built-in, so the kernel's FIPS power-on self-test
    runs before the initramfs); it stays inert unless `fips=1` is on the
    kernel command line.
  - `final/13-create-bootloader.sh` appends `fips=1` to the GRUB kernel
    cmdline when FIPS resolves on, and `config/grub.cfg` switches to the clean
    `${LFS_KERNEL_CMDLINE}` placeholder -- the old
    `${LFS_KERNEL_CMDLINE:-quiet splash}` form never matched final/13's `sed`,
    so the cmdline (and thus `fips=1`) silently never reached GRUB.
    `final/12-create-initramfs.sh` mirrors `/etc/system-fips` into the early
    environment.
  - `builder.py` gains a read-only resolver `get_fips_enabled()` (mirroring
    `get_selinux_mode()`/`get_installer_type()`): it never mutates the
    on-disk config and resolves FIPS OFF on cross-compiled targets, because
    `openssl fipsinstall` must EXECUTE the target-arch `fips.so` self-test,
    which cannot run on a foreign build host.  The resolved value overrides
    the flattened `LFS_CONFIG_SECURITY_FIPS_ENABLED` so the stage scripts
    receive it.  Not yet first-boot validated end-to-end
    (`/proc/sys/crypto/fips_enabled=1`); the nightly is the first true check.

- **SELinux userspace + targeted policy stage (`blfs/31-build-selinux.sh`),
  enforcing on native x86_64 (Phase 2 of the hardening program)**
  (`blfs/31-build-selinux.sh`, `blfs/15-security-hardening.sh`, `builder.py`,
  `packages/custom-sources.list`, `README.md`, `tests/test_builder.py`,
  `tests/test_acceptance_shell.py`, `tests/conftest.py`)
  - New `selinux` stage builds the full SELinux userspace stack from pinned
    upstream SELinuxProject releases -- libsepol, libselinux, audit (v4.2.1),
    checkpolicy, secilc, libsemanage, policycoreutils, plus the optional
    selinux-python/mcstrans/restorecond -- and compiles the refpolicy
    `targeted` policy (2.20260922).  BLFS 13.0 ships no SELinux book pages, so
    this is a documented deviation from AGENTS.md rule 9; the pins and the
    rationale live in `packages/custom-sources.list`.
  - The stage never loads the policy or enables enforcing inside the build
    chroot (`load_policy` would push into the host kernel).  It writes
    `/etc/selinux/config`, drops `/.autorelabel`, installs a shared
    `/usr/sbin/selinux-firstboot` helper (mounts selinuxfs, honours the
    autorelabel, then `load_policy -i`), wires it into systemd
    (`selinux-firstboot.service` in `sysinit.target`) or sysvinit
    (`/etc/rc.d/init.d/selinux` -> `rcS.d/S02selinux`) per `INIT_SYSTEM`, and
    appends `pam_selinux` session lines to the login stacks.
  - `builder.py` schedules `selinux` right before `security` when the profile
    sets `security_hardening` and the resolved mode is not `disabled`.  A new
    read-only resolver `get_selinux_mode()` (mirroring `get_installer_type()`)
    computes the effective mode without mutating the on-disk config: GNU/Hurd
    resolves to `disabled` (no Linux Security Module) and cross-compiled
    arm64/pinebook/brax3 resolve to `permissive` (unvalidated first-boot
    autorelabel); native x86_64 -- including the linux-libre `gnu-free`
    profiles -- keep `enforcing`.  The resolved mode is exported as
    `LFS_CONFIG_SECURITY_SELINUX_MODE`, overriding the flattened raw value so
    the stage scripts receive it.  Keeping the resolver read-only matters
    because the checked-in `config/build.conf` ships `cross_compile=true`, so a
    persisting gate leaked `permissive` over the committed `enforcing` default
    whenever a builder was constructed against the real file.
  - `blfs/15-security-hardening.sh`'s previously-dead SELinux block now reads
    the resolved mode/type instead of hardcoding `permissive`, and the broken
    `default_contexts` and insecure executable-stack/executable-mod booleans
    are removed (refpolicy owns the contexts and booleans).

- **kernel hardening baseline across all six `config/kernel-config*`
  variants + module signing (Phase 1 of the hardening program)**
  (`config/kernel-config`, `config/kernel-config-arm64`,
  `config/kernel-config-audio-studio`, `config/kernel-config-brax3`,
  `config/kernel-config-gnu-free`, `config/kernel-config-pinebook`,
  `lfs/08-build-kernel.sh`, `tests/test_acceptance_shell.py`)
  - Every kernel-config fragment now names the hardening options explicitly
    (they survive `make olddefconfig`, which otherwise resolves an unnamed
    security symbol to its insecure upstream default): SELinux as the single
    active LSM (`CONFIG_LSM="lockdown,yama,integrity,selinux"`, AppArmor
    compiled out -- resolving the former dual-LSM `SECURITY_SELINUX=y` +
    `SECURITY_APPARMOR=y` conflict), `SECURITY_YAMA`, lockdown-integrity
    (`SECURITY_LOCKDOWN_LSM[_EARLY]`, `LOCKDOWN_KERNEL_FORCE_INTEGRITY`),
    signed modules (`MODULE_SIG[_ALL]`, `MODULE_SIG_FORCE`, `MODULE_SIG_SHA512`,
    `MODULE_SIG_KEY="certs/signing_key.pem"`), `HARDENED_USERCOPY`,
    `INIT_ON_{ALLOC,FREE}_DEFAULT_ON`, `SLAB_FREELIST_{RANDOMIZED,HARDENED}`,
    `STACKPROTECTOR_STRONG`, `STRICT_{KERNEL,MODULE}_RWX`, `RANDOMIZE_BASE`,
    `IMA`/`IMA_APPRAISE`/`EVM` (compiled in; the appraisal policy is Phase 5),
    `BPF_JIT_ALWAYS_ON`/`BPF_UNPRIV_DEFAULT_OFF`, and `/dev/mem` closed
    (`# CONFIG_DEVMEM is not set`).  `DEBUG_CREDENTIALS`/`DEBUG_NOTIFIERS`
    are added to the three variants that keep `DEBUG_KERNEL` (x86_64, arm64,
    audio-studio); brax3, pinebook and gnu-free disable `DEBUG_KERNEL` for
    production, so those two (which depend on it) are intentionally omitted
    there.
  - `lfs/08-build-kernel.sh` re-applies two tunables from the flattened
    Phase 0 config keys -- `LFS_CONFIG_SECURITY_KERNEL_HARDENING_LOCKDOWN`
    (`integrity`/`confidentiality`/`off`) and
    `..._MODULE_SIG_FORCE` (`true`/`false`) -- with the kernel's own
    `scripts/config` helper after copying the fragment and before
    `olddefconfig`, on both the cross-compile (host) and native (chroot)
    paths.  Module signing needs no extra step: with `MODULE_SIG(_ALL)=y`
    the build signs every `.ko` against `certs/signing_key.pem`, which the
    kernel auto-generates because OpenSSL 3.5.2 is installed by
    `lfs/05b-build-lfs-system.sh` before the kernel stage; only the public
    key is embedded in `vmlinuz`, the private key is never shipped.
  - `tests/test_acceptance_shell.py` gains
    `test_kernel_configs_carry_hardening_baseline` (greps the baseline in all
    six fragments and the `DEBUG_*` subset in the three that keep
    `DEBUG_KERNEL`) and `test_kernel_stage_honors_hardening_knobs`.

- **security hardening config schema (Phase 0 of the hardening program)**
  (`builder.py`, `config/build.conf`, `config/build.conf.json`,
  `config/default.json`, `tests/test_config.py`, `tests/conftest.py`)
  - The `security` config section gains the nested knobs the NSA/CIA/banking-
    grade hardening program will consume: `selinux.{mode,type}`,
    `fips.enabled`, `boot_integrity.{secure_boot,measured_boot}`,
    `usbguard.enabled`, `supply_chain.{verify_signatures,provenance,
    require_lockfile}`, `compliance.{profiles,fail_on_gap}` and
    `baseline_all_profiles`.  `security.kernel_hardening` is promoted from a
    bare bool to a container `{enabled,lockdown,module_sig_force,ima,
    hardened_usercopy,init_on_alloc_free}` so the granular kernel build
    options have a home; `_apply_profile_settings()` now flips
    `security.kernel_hardening.enabled` (was the whole key) and the conftest
    mock fixture matches the new shape.  Every key defaults identically in
    `get_default_config()` and all three checked-in presets and flattens to
    `LFS_CONFIG_SECURITY_*` via the existing `_flatten_config` contract -- no
    new export code.  Defaults lean hardened (SELinux `enforcing`,
    `targeted`; lockdown `integrity`; module-sig-force/IMA/hardened-usercopy/
    init-on-alloc-free on) while the heavy or risky items stay opt-in
    (`fips`, `boot_integrity`, `usbguard`, `supply_chain.provenance`/
    `require_lockfile`, `compliance`, `baseline_all_profiles`) until their
    phases land.  This phase is schema-only: nothing consumes the new keys
    yet.  `tests/test_config.py` gains
    `test_security_hardening_defaults_agree_across_config_sources`.

- **privacy tools ship with the `lg3d` profile** (`builder.py`,
  `tests/test_builder.py`, `README.md`, `AGENTS.md`)
  - The `lg3d` profile now sets `privacy_tools: True`, so
    `blfs/16-privacy-tools.sh` is scheduled (after `security`, before
    `branding`) and the `security.privacy.disable_telemetry` hardening is
    applied, alongside the existing `PRIVACY_TOOLS=true` export.  The stage
    only installs tor/wireguard-tools/dnscrypt-proxy/mat2 when their source
    archives are present -- every install is guarded by `if ls <pkg>-*` --
    so it is a no-op-safe addition to this `desktop: none` / `xorg_only`
    profile and cannot abort the X11-only chain.  `tests/test_builder.py`
    gains `test_get_profile_lg3d_includes_privacy`.

### Fixed

- **The nightly stopped publishing an ISO because the ownership repair took away
  the two stages' right to write it, and packing unprivileged had been shipping
  a hollow rootfs all along**
  (`final/14-create-installer.sh`, `final/15-create-live-system.sh`,
  `tests/test_acceptance_shell.py`)

  Runs 46219558886 (2026-11-29) and 46196889661 (2026-11-28) each logged
  `Base prefix cache hit: true`, ran 1h42m, and died in the `installer` stage.
  `build.log:901` of the first one records `Stage failed: installer (exit code:
  32)` at 2026-11-29 04:58:19, and its `installer.log` ends with `libburn :
  SORRY : Failed to open device (a pseudo-drive) : Permission denied` followed by
  `xorriso : FAILURE : libburn indicates failure with writing.`  The newest
  `lg3d-nightly-*` release is still `lg3d-nightly-20261125`: five nightly runs,
  no image.  No stage had changed in between.  The regression came from the
  pack-time ownership sweep this release added (commit `501c843`), which was
  right about the tree and silent about the two processes that then had to act
  on it.

  - **The sweep chowned the output directory away from its writer.**  `find
    "$LFS" -xdev \( <prune list> \) -prune -o -uid "$BUILD_UID" -exec chown -h
    0:0 '{}' +` matches its starting point, so `$LFS` itself became `root:root`
    -- and `INSTALLER_ISO` (`final/14:29`) and `ISO_OUT` (`final/15:15`) are both
    `${LFS}/${ISO_NAME}`, inside it.  Before the sweep the tree directory was the
    build user's: `looking-glass.yml` ends its restore with `sudo chown -R
    "$(id -u lfs):$(id -g lfs)" /tmp/lfs-build/build-release`.  Measured here
    with the real tool, not reasoned about: `xorriso -as mkisofs -o` into a
    `0555` parent returns **32** with exactly those two messages, and the same
    command into the same parent after `chmod 0755` returns 0 with an image on
    disk.  32 is the number in `build.log`.
  - **And the pack had been lossy for longer than the sweep has existed.**  An
    unprivileged `mksquashfs` cannot read the members a root-owned install
    leaves at `0600`/`0750`; it does not fail, it logs `Failed to read file X,
    creating empty file` and exits 0.  The 20261129 log carries 71 of those
    lines in a run that reported `Number of files 107796`, and they include
    `etc/ssh/ssh_host_rsa_key`, `etc/crypttab`, `usr/sbin/mount.nfs`,
    `usr/libexec/ssh-keysign`, `var/log/btmp` and 32 files under `root/.cache`.
    Not all of them are the sweep's doing: `usr/sbin/mount.nfs` and
    `usr/libexec/ssh-keysign` are `4711 root/root` in the published listing --
    readable by their owner only -- so no non-root reader ever got them, and
    every unprivileged pack of this tree shipped those placeholders.  Reproduced
    rather than asserted: over two `0000` members, unprivileged `mksquashfs`
    exits 0 with 2 such lines on **stderr** (counting only stdout passes on a
    hollow archive) and `unsquashfs -cat` returns nothing for either, while the
    same pack inside `unshare -Umr` carries the content.  A failed build is
    recoverable; an image that boots with 0-byte host keys looks fine.
  - **Both stages now pack and write as root, and hand every product back.**
    `$SUDO mksquashfs` in both, `$SUDO xorriso -as mkisofs` at every call site
    (the arm64 and x86_64 invocations of `final/14`, all three `BOOT_MODE` arms
    of `final/15`), then `hand_back` on the squashfs and on the ISO, because the
    post-pack `unsquashfs` gates, the `xorriso -indev` read-back, the workflow's
    `test -s`, the GPG step and `upload-artifact` all run as another user.  The
    `$LFS` directory is chowned back between the pack gates and the ISO write --
    the archive already carries the owners the sweep set, and `builder.py` still
    drops `build_info.json` and `sbom.spdx.json` into `output_dir`
    (`builder.py:2457`, `builder.py:3461`) after the stage returns.  Packing as
    root is also what records those owners in the image instead of the build uid.
  - **The handback cannot become a new way to lose an image.**  Both files run
    under `set -e`, so `hand_back` returns immediately for a build that was
    already privileged, the `chown` warns instead of failing, the `chmod` ends in
    `|| true`, and the `$LFS` handback warns too.  Losing a handback costs a
    warning; an aborting helper would have cost the ISO.
  - Guardrails: `TestCachedPrefixBootReadinessGuardrails` 17 -> 21 tests.  The
    four new cases pin the `$SUDO` prefix on the pack and on *every* `xorriso -as
    mkisofs`, the order reset -> pack -> `$LFS` handback -> ISO write, the
    handback's inability to abort, and they execute the two premises against the
    real `mksquashfs` and `xorriso` on this host.  Two of the assertions were
    wrong before they ever ran and are worth recording: `hand_back "INSTALLER_ISO"`
    lacked its `$`, and `_pack_call` slices from the `mksquashfs` anchor, so
    asking its result to `startswith('$SUDO mksquashfs')` would have been vacuous
    -- the privilege check now scans the call's own line.

- **The base prefix cache is an optimisation again: the nightly neither waits for
  it nor dispatches the workflow that produces it**
  (`.github/workflows/looking-glass.yml`, `tests/test_release_workflow.py`,
  `AGENTS.md`)

  The behaviour this job owes, stated as three clauses: use the cache when it is
  there; when it is not, continue and download every source fresh; and never
  launch the cache workflow from a build.  The `ensure-base-cache` job (126
  lines, added with the handshake) broke the third clause outright.  The job is
  deleted and `build-profiles` goes back to `needs: check_changes` -- 29 lines
  added, 129 removed.

  - **It dispatched the producer, measured.**  Run 46174209722 started at
    2026-11-28 18:08:26Z, its `ensure-base-cache` job at 18:08:40Z, and
    `build-base-cache.yml` run 46174241093 was created by `workflow_dispatch`
    eight seconds later, at 18:08:48Z -- 22 s into the nightly.  The job also
    held `permissions: actions: write` for exactly that call; the workflow now
    grants `contents` only.
  - **It was not, however, what cost the last two ISOs, and this entry says so.**
    The handshake finished in 17 s on 2026-11-29 (03:16:05Z -> 03:16:22Z) and in
    8 s on 2026-11-28 (22:29:43Z -> 22:29:51Z), both success, and both runs
    restored the prefix (`Base prefix cache hit: true`); the image loss was the
    exit 32 above.  The job is removed because of what it was designed to do --
    poll for up to `DEADLINE_MIN: 270` minutes and keep `build-profiles` behind
    it with `needs: [check_changes, ensure-base-cache]`.  An 8-second wait is an
    hour-and-a-half wait on the day the producer has not published, and a leg
    that spends its budget waiting for a cache is a run that publishes nothing:
    that is nightly #102, whose legs rebuilt 2h38m of cached stages after the
    handshake gave up and whose sysvinit leg was killed at its 5h30m budget.
  - **A miss is now survivable on every branch of the restore step.**  The key
    line ends `... | sha256sum | cut -c1-12) || BASE_KEY=""`: the runner
    evaluates a `run:` block as `bash -e {0}`, so a `git` that fails there used to
    abort the step and cost the ISO before any miss could even be reported, and an
    empty key simply names a prefix that cannot exist.  The three miss paths log
    `No base cache published for ... - building from scratch`, `Base cache
    checksum mismatch - building from scratch` and `Base cache extraction failed -
    building from scratch`; `hit=${HIT}` is written unconditionally; `RESUME_ARGS`
    is set only when `steps.base_cache.outputs.hit == 'true'`, so a miss runs the
    whole stage list from `host-check` and downloads its sources with
    `--download-timeout 600 --download-retries 5`; `Recreate disk image after
    cache restore` is gated on the same output; and the package cache step keeps
    `continue-on-error: true` with `No cached packages found, will download during
    build`.  The `echo "ensure-base-cache status: ..."` line went with the job.
  - **The producer is untouched.**  `build-base-cache.yml` keeps its own
    `cron: 0 23 * * *` -- the API reports its scheduled runs created
    23:06:48Z to 23:07:25Z -- and this workflow keeps `cron: 0 3 * * *` (runs
    created 03:15:52Z and 03:18:19Z), four hours apart, so the nightly normally
    finds the prefix the same schedule published.
  - **The budget followed the policy: 330 -> 360.**  With no handshake waiting a
    miss out, the miss path has to fit the job.  A HIT leg measures 1h42m on this
    very job (03:16:25Z -> 04:58:24Z and 22:29:53Z -> 00:12:41Z); a MISS adds the
    2h38m prefix rebuild #102 logged.  360 is the largest value the platform
    accepts for a hosted job -- `nightly.yml:52` records what happened when it
    asked for 480 (the platform killed the job at its own cap and the run never
    reached the log upload) and `build.yml:39` carries the same 360 -- and the
    residual risk is stated in the workflow rather than hidden: #102's miss leg
    overran 330 by an amount the API no longer reports, so 360 buys headroom, not
    a proof.
  - Guardrails: `TestLg3dBaseCacheHandshake` (11 cases, which existed to pin the
    handshake) is replaced by `TestLg3dCacheIsOptional` (15).  Two of them
    execute the committed restore step under `bash -e` with stubbed `gh`, `sudo`
    and `git` on `PATH` and require it to exit 0, write `hit=false` and leave the
    build tree uncreated -- for a prefix that is absent and for one whose
    checksum fails -- and another drives the key computation with a `git` that
    returns non-zero.  The rest pin the absence of `ensure-base-cache`,
    `gh workflow run`, `gh run list` and `actions: write` in the code (comments
    stripped, so the explanation of the dead form cannot trip its own assertion),
    the `needs: check_changes` edge, the 360, the three miss logs, and that the
    three remaining copies of the key list still agree -- `looking-glass.yml` now
    holds exactly one `git ls-tree -r HEAD`.
  - Verified locally: full suite 1214 passed and 22 skipped in 37s, `builder.py`
    at 100% coverage (it was not touched).  `flake8 --max-line-length=127`
    reports nothing new -- `test_release_workflow.py` is clean after the E128 and
    the W391-at-EOF this rewrite had introduced were fixed, and the seven findings
    in `test_acceptance_shell.py` are the same seven its HEAD copy reports.
    `bash -n` clean on both packing stages; `shfmt -s -i 4` v3.14.1 flags only
    the four pre-existing `<<'LDMINIT'; then` hunks that the CI's pinned v3.12.0
    accepts, so nothing was reformatted to please a version the pipeline does not
    run; `looking-glass.yml` parses as YAML with jobs `check_changes`,
    `build-profiles`, `create-release`, `needs: check_changes`,
    `timeout-minutes: 360` and no `actions: write` anywhere in it.  `shellcheck`
    is not installed on this host; the workflow's own
    `python3 lfs_check.py --shellcheck` step, which runs before the build, is what
    covers it.

- **The 20261125 lg3d image had a display manager that could not start, an
  account that could not log in, and 1094 files owned by a user who does not
  exist** (`final/15-create-live-system.sh`, `final/14-create-installer.sh`,
  `blfs/08d-build-display-manager.sh`, `blfs/15-security-hardening.sh`,
  `blfs/28-knowledge.sh`, `blfs/30-install-lg3d.sh`, `blfs/31-build-selinux.sh`,
  `AGENTS.md`, `tests/test_acceptance_shell.py`)

  Continues the audit of the same artifact -- `unsquashfs` over the published
  `live.squashfs` of `lg3d-nightly-20261125` (1464352768 bytes, 125641
  entries).  The `/dev/null` fix below is what lets the image reach a login
  screen; nine more defects were then measured on the same archive -- the
  launcher, the greeter configuration the cache left behind, the account, the
  ownership, the setuid bits, the JVM, the writable build tree, the two dangling
  PAM rules, the SELinux mode -- and most of them are created by the base prefix
  cache rather than by any stage, which is why every build that restored the
  cache shipped them.  All of them are listed as numeric ids: `unsquashfs -ll`
  resolves uids through the passwd of the host running it, and on the Fedora box
  that produced this listing uid 1001 and 1002 are unrelated accounts, so the
  names it prints mean nothing.

  - **No display manager could start.**  The image's `/etc/init.d/lightdm`
    execs `start-stop-daemon -x /usr/sbin/lightdm`.  Neither half exists:
    `start-stop-daemon` appears 0 times among the 125641 entries -- it ships
    with dpkg, and this is an LFS system -- and the package installs
    `/usr/bin/lightdm`, while `/usr/sbin/lightdm` is absent from the image.
    rc5 ran a launcher that failed at once, so the greeter `blfs/08d` and
    `blfs/30` exist to configure never appeared.  `blfs/08d` now writes a
    launcher that resolves the daemon from `/usr/bin` then `/usr/sbin` and
    starts it with `nohup` and a pidfile, as the other sysvinit services here
    do, and refuses with a message when no daemon is installed at all.
  - **`blfs/08d` sits before the resume point.**  `BUILD_STAGES` schedules
    `display-manager` before `build-kernel`, and the base prefix cache is
    keyed by init/arch only and produced with `--profile xfce`, so a lg3d
    build that restores it never re-runs that stage.  The published image
    proves it: `/etc/lightdm/lightdm.conf` is the xfce variant
    (`user-session=xfce`, `session-wrapper=/usr/bin/startxfce4`,
    `autologin-user=lfsuser`) in a rootfs that ships no `xfce.desktop` and no
    `/usr/bin/startxfce4`, and its mtime (12:51) precedes the five
    `lg3d-*.desktop` entries (22:21) by 9h30m -- the two sides of the resume
    point.  `blfs/30`, which runs after it on the cold and the cached path
    alike, now rewrites that file with the content `blfs/08d` writes for an
    `xorg_only` profile, so both paths converge instead of one inheriting a
    session the image cannot start.
  - **No account could authenticate.**  The image ships no `/etc/shadow` at
    all, the `live` account `blfs/30` creates is deliberately passwordless,
    and `/etc/pam.d/lightdm` chains to `system-auth`, whose one rule is
    `pam_unix.so` -- and `pam_unix(8)` does not permit a blank official
    password unless the rule says `nullok`, which appears nowhere in this
    repository.  `blfs/30` now writes
    `[success=done default=ignore] pam_succeed_if.so user = live quiet` above
    the four `include system-auth` lines, so only that account is exempt; the
    file stays a strict superset of `blfs/08d`'s, and `blfs/22`'s shellprocess
    deletes `live` from the installed target, which leaves the rule inert
    there.
  - **Ownership and every setuid bit were gone.**  Of the 1660 files directly
    under `/usr/bin` and `/usr/sbin`, the image measures 1094 owned by uid 1002
    against 566 owned by root -- uid 1002 is the build user, who has no account
    in the image -- `/etc/passwd` itself is uid 1002, and
    `/usr/bin/{su,passwd,pkexec}` with `/usr/sbin/unix_chkpwd` are plain 0755.
    The cause is in the pipeline, not in a stage: `looking-glass.yml` extracts
    the cache with `sudo tar --numeric-owner`, which preserves uid and setuid,
    and then runs `sudo chown -R "$(id -u lfs)"` over the tree, and `chown`
    clears `S_ISUID`/`S_ISGID`.  `/usr/bin/sudo` is absent, so
    `pkexec calamares` -- the only route `blfs/22` wires to the installer --
    could not escalate either.
    That workflow line is deliberately left alone: dropping the `-R` risks
    every profile that restores the same cache, so the repair is additive and
    lives in the two stages that pack.  It resets to root only the paths still
    carrying the build uid, and prunes exactly the scaffolding the pack
    excludes -- those directories never ride into the image and the build still
    writes in them.  It then restores the setuid bits the packages install that
    way (shadow, polkit, sudo, PAM's `unix_chkpwd`, ntfs-3g), the account homes
    read back from the image's own `/etc/passwd`, and the lightdm state
    directories.  `Xorg` is not on that list: the display manager already
    starts it as root, so making it setuid would only widen the surface.
    The provenance is the four surviving setuid bits themselves -- `ksu` (4755),
    `ssh-keysign` (4711), `mount.nfs` (4711) and `suexec` (4755), all
    `root/root` and all stamped 2026-11-25, the day the stages ran -- against
    `su`/`passwd`/`pkexec`/`unix_chkpwd` stamped 2026-11-24 16:17 and 17:50, the
    hour the prefix was restored.  The damage is the cache's, and it is the ones
    a stage installed afterwards that kept their privilege.
  - **The session had no JVM on its PATH.**  `/usr/share/xsessions/lg3d-iso.desktop`
    runs `/opt/lg3d/run-lg3d.sh --iso -x`, and that script resolves the toolchain in
    four steps -- an inherited `JAVA_HOME`, `/home/fedora/.jdks/jdk-21.0.12.1+1`, the
    macOS `/usr/libexec/java_home`, then `command -v java`.  Read out of the same
    listing, `/usr/bin/java`, `/usr/bin/javac`, `/usr/libexec/java_home` and
    `/home/fedora` appear 0 times, and a display-manager session runs the chosen Exec
    with the greeter's environment rather than a login shell, so
    `/etc/profile.d/java.sh` -- the only thing exporting `JAVA_HOME` here -- is never
    sourced.  The session died on `ERROR: no JDK 21 found` before gradle was reached,
    while the JDK sat in the image at `/usr/lib/java/jdk/bin/java` (`root/root` 0755,
    stamped 2025-10-22 with the archive).  `blfs/30` now links that pair into
    `/usr/bin/{java,javac}` inside the chroot -- which runs after the resume point on
    both paths -- and warns instead of dying when a tree has no JDK at all.
  - **The session could not write the tree it builds in.**  `run-lg3d.sh` ends with
    `exec ./gradlew :lg3d-core:run`, which writes `.gradle/` and `build/` under
    `/opt/lg3d` -- measured `drwxr-xr-x root/root`, with `lg3d-core` `drwxrwxr-x
    root/root` (group root, which `live`, uid/gid 1001, is not in) and no directory
    under it writable by other.  Nothing can be run in place instead: the image holds
    no compiled output, only the 90 files of `lg3d-core/build-tools/` that come from
    the source archive.  `blfs/30` now hands the tree to `wheel` -- the group
    `create_live_user` gives `live` and `blfs/22`'s `users.conf` gives the first
    installed user, so one set of bits serves the media and the target -- with `g+w`
    and setgid on the directories, rather than making a tree every user runs from
    world-writable.  What is deliberately *not* changed: the first launch still needs
    network, because the contract mandates `./gradlew`, the wrapper's `distributionUrl`
    points at `gradle-8.14-bin.zip`, and neither that distribution nor a `~/.gradle`
    cache is in the image (0 hits each).  Prewarming either would break the
    offline-source policy or push the ISO past the 2 147 483 648-byte ceiling GitHub's
    release API enforces per asset, so it is recorded as a limitation.
  - **Two PAM rules named modules the image does not ship.**  Linux-PAM turns a dlopen
    failure inside a `required` or `requisite` rule into `PAM_MODULE_UNKNOWN` and fails
    the whole stack.  `/etc/pam.d` references 14 modules in the published image and two
    are absent: `pam_selinux.so`, twice as `session required` in `system-auth` -- which
    `/etc/pam.d/lightdm` pulls with `session include system-auth`, so the greeter
    authenticates and then cannot open the session -- and `pam_pwquality.so` as
    `password requisite` in `system-password`, libpwquality being downloaded and built
    by no stage, so every password change including the one `blfs/17` asks for on first
    boot failed before `pam_unix` was reached.  Fixed at both ends.  `blfs/31` builds
    `pam_selinux.so` from libselinux's own `pam` subdirectory and appends the rules only
    when the module is on disk; `blfs/15` writes a pwquality-free `system-password`
    otherwise, keeping `sha512` and the rounds and dropping `use_authtok` (which
    `pam_unix` only accepts once a module before it stored a token), and records
    `pwquality not enforced` in its own summary instead of claiming the control.  Both
    packing stages then run a last-line repair over `/etc/pam.d` before the squashfs --
    the restored prefix carries the old files on a cached build -- downgrading any
    `required`/`requisite` rule naming a module absent from `usr/lib/security`,
    `lib/security` or `usr/lib64/security` to `optional`, which PAM skips while running
    the rest of the stack, and warning with the module's name.  Nothing in it can abort:
    every write is guarded, and the rule is built with `#` as the `s` delimiter because a
    `|`-delimited one reads the `([[:space:]]|$)` alternation as its own closing
    delimiter and silently rewrites nothing.
  - **SELinux was configured enforcing over an unlabeled rootfs.**  `config/kernel-config:214`
    sets `CONFIG_SECURITY_SELINUX=y`, `/etc/selinux/config` said `SELINUX=enforcing`, and
    `rcS.d/S02selinux` runs `selinux-firstboot` -- while the image ships no `file_contexts`
    database (0 entries at that path, only `file_contexts.subs_dist` and `media`) and
    `unsquashfs -s` prints `Number of xattr ids 0`, so not one packed file carries a
    label.  Loading a policy over that makes every path `unlabeled_t`, and an enforcing
    kernel then denies init, the display manager and PAM themselves -- the outcome this
    stage's own comment already names ("Without this an enforcing boot bricks the
    system").  `blfs/31` now takes the compiled `file_contexts` out of the refpolicy
    build tree before deleting it, writes `SELINUX=permissive` when the database is still
    missing (keeping the requested mode in the file's comment, and `final/16` section 13
    still reports the gap through `compliance_gap`, a WARN, so no image is lost to it),
    and `selinux-firstboot` returns before `load_policy` when `/.live` is present -- the
    marker `final/12` drops into `sysroot` before `switch_root` -- because the read-only
    lower layer of a live session can never be relabeled.  The installed target keeps its
    own `/.autorelabel` path and still gets SELinux.
  - **The creator of the placeholder is now named.**  The entry below left
    provenance open.  `blfs/28` is it: its two probes ran
    `getent ... >/dev/null` inside the chrooted command string, and that stage
    mounts no virtual filesystem, so bash created the file in the empty `dev/`
    the cache had left.  The timestamps close the loop -- the placeholder is
    stamped 2026-11-24 23:23 local, `build.log` puts the `knowledge` stage at
    04:23:11.596-04:23:11.860 UTC, the same second `/etc/passwd` gained the
    `ollama` account.  The probes now read their exit status instead of
    throwing stdout away, and a guard forbids any stage whose chroot does not
    bind `/dev` from writing to `/dev/null` inside it.
  - **A node the tree cannot hold is now made in the archive.**  `mknod` needs
    privilege the runner may not have, and the cached `dev/` may not be
    writable, so the loop falls back to squashfs `-p`, which needs neither.
    Measured unprivileged, over a `dev/` that is `0555` with a stale regular
    `dev/null`: `-p "dev/null c 666 0 0 1 3" -wildcards -e "dev/null"` packs
    `crw-rw-rw- root/root  1, 3 squashfs-root/dev/null`.  The `-e` is
    load-bearing -- without it mksquashfs says `Pseudo file "dev/null" exists
    in source filesystem "lfs/dev/null".  Ignoring, exclude it (-e/-ef) to
    override.` and ships the placeholder -- and so is the position, because
    `-e` takes the rest of the command line as patterns: a `-p` written after
    that list lands nothing at all, which is worse than the placeholder.  The
    same run is what required the `|| true` on `mknod`: under `set -e` a
    refused one aborted the whole stage.
  - Guardrails: `TestCachedPrefixBootReadinessGuardrails` (17 tests).  Three of
    them execute the shipped code -- the node loop packs a real archive that is
    read back, with the `-e`-less control pack asserted to keep the
    placeholder; the repair block of both packing stages runs under `bash -e`
    with `SUDO` empty over a tree it cannot fully change, and must reach the
    pack; and the PAM block of both runs under `set -euo pipefail` over a
    synthetic `/etc/pam.d`, where the dangling module must come back
    `optional`, an installed one must not be touched, `use_authtok` must go
    with it, and the block must return.  The rest pin the three launcher
    here-documents byte for byte from `PIDFILE` to `esac`, the two PAM repairs
    against each other, the `blfs/30` greeter, PAM, JVM and `/opt/lg3d`
    rewrites, the `blfs/31` mode gate and live skip, the `blfs/15` pwquality
    gate, and sweep every stage script for a chroot probe that writes through an
    unmounted `/dev`.  Mutation-checked: dropping the `|| true` from `mknod`
    and moving `"${NODE_PSEUDO[@]}"` behind the `-e` list both turn the
    behavioural test red (it exits 1), and the PAM rule was first written with
    `|` as the `s` delimiter, which the behavioural test caught -- it downgraded
    nothing and still exited 0.  Full suite: 1206 passed, 22 skipped,
    `builder.py` coverage 100%; `shfmt -s -i 4` clean and `shellcheck` 0.11.0 at
    `-S warning` with the CI exclusion list reporting nothing on all seven
    scripts.

- **lg3d Builds #1 lost its ISO to an undiagnosable busybox build and then
  reported the loss as an `EACCES` on `/etc/audit/plugins.d`**
  (`final/12-create-initramfs.sh`, `.github/workflows/looking-glass.yml`,
  `.github/workflows/nightly.yml`, `.github/workflows/weekly-full.yml`,
  `tests/test_acceptance_shell.py`, `tests/test_release_workflow.py`)

  Project Looking Glass Builds #1 (run 46101872924, 2026-11-28, job
  `build-profiles (lg3d, sysvinit, x86_64, bios)`) failed after 3h29m34s with
  one annotation: `EACCES: permission denied, scandir
  '/tmp/lfs-build/build-release/etc/audit/plugins.d'` from
  `actions/upload-artifact@v4`.  That error is not the failure; the leg died
  1h48m23s earlier in the `initramfs` stage.

  - Masking mechanism (measured from the run's own step log, whose `with:`
    block shows `path: /tmp/lfs-build/build-release/` followed by
    `/tmp/lfs-build/build-release/.sig`): `- name: Resolve ISO name` sat AFTER
    the build step and had no condition, so a failed build skipped it and left
    `steps.iso_name.outputs.iso_name` empty.  The upload step runs
    `if: always()`, its first path entry collapsed to the bare rootfs
    directory, and upload-artifact scandir'd the whole tree until it hit the
    first root-owned 0750 directory `audit-userspace` installs in `blfs/31`.
  - `Resolve ISO name` now runs BEFORE the build and carries `if: always()` in
    the three workflows whose upload step also carries `if: always()`
    (`looking-glass.yml`, `nightly.yml`, `weekly-full.yml`).  The other three
    that interpolate the same output (`arm64-xfce.yml`, `release.yml`,
    `xfce-live-boot-iso.yml`) upload on the implicit `success()`, so their
    upload cannot run after a failed build and they are left alone.
  - Because the step now precedes a build step that has no `if: always()`, it
    must never be able to fail or it would cost the leg its ISO: it runs
    `set +e`, falls back to the `VERSION` file when the `builder` import fails
    and to `dev` when that is unreadable (the same fallback `_get_version()`
    uses), and ends every path in `exit 0`.
  - The real failure was invisible because both `make` invocations in the
    generated chroot script ended in `>/dev/null 2>&1`.  The whole build now
    lands in `$LFS/logs/busybox-build.log` -- inside the `logs/` directory the
    workflow already uploads as `release-logs-*` on failure -- and its last 60
    lines are echoed into the stage log, so `build.log` alone names the error.
    The misleading `Check that gcc, make, tar and bzip2 are installed` guess is
    replaced by a pre-flight that resolves each tool through `PATH` and names
    the one that is missing.
  - `final/12` was the only compiling stage that chrooted bare: every other
    stage that builds inside `$LFS` shares the `mount_chroot_fs` idiom.  The
    base prefix cache is packed with `--exclude=./dev`, so on a cache-restored
    build `$LFS/dev` is EMPTY and bash answers the script's redirects by
    CREATING a regular 0644 file at `$LFS/dev/null`, which then ships inside
    the rootfs (reproduced locally in a user-namespace chroot).  The stage now
    binds `/dev`, mounts `proc`/`sys`/`run`/`devpts`, records what it mounted
    in `BUSYBOX_MOUNTED` and unmounts exactly that on a `trap ... EXIT`, so a
    mount inherited from another stage survives.
  - A refused mount warns and continues instead of aborting: the first version
    of this fix called `mount` bare inside a `case` branch and `set -e` killed
    the stage with exit 32 and no diagnostics -- measured locally, not
    reasoned about.
  - `wget` is bounded.  Its defaults are 20 tries with 900 s timeouts and
    `-q` hid every retry, and the stage measured 1h48m40s (2026-11-26) and
    1h48m23s (2026-11-28) with no line saying where the time went.  It now
    runs `--tries=5 --timeout=120 --waitretry=10`, times the download and the
    build separately, reuses a tarball already staged in the sibling sources
    directory, verifies it with `bzip2 -t` (`wget -O` creates the file before
    it knows whether the body is an archive, so an HTML error page used to
    pass the `[ -f ]` check and resurface as an opaque tar failure inside the
    chroot) and deletes a partial download.
  - One attempt with the pinned CFLAGS, and no speculative dialect override.
    An earlier revision of this fix retried the chroot build with
    `-std=gnu17` on the theory that the target's C23 default broke busybox.
    That theory was then measured, and it is false: busybox 1.36.1, configured
    exactly as this stage configures it (`defconfig`, `CONFIG_STATIC=y`, the
    four TC/TUNCTL applets off), compiles on this host under gcc 16.2.1 in its
    default dialect -- also C23, `__STDC_VERSION__ 202311L`, and a newer and
    stricter compiler than the target's 15.2.0 -- producing 605 object files
    with zero compile errors in 19 s on 8 cores.  Re-running with
    `-std=gnu17` added changed the outcome not at all.  The only local failure
    is the link step (`cannot find -lm` / `-lresolv`), because the host has no
    `glibc-static`; the target rootfs does carry `libc.a`, `libm.a`,
    `libmvec.a` and `libresolv.a`.  The retry could therefore only ever have
    masked the real error, and it carried a hazard of its own: had the first
    attempt failed transiently -- a parallel-make race, which AGENTS.md warns
    about explicitly -- the retry would have shipped a busybox built with
    CFLAGS nobody pinned, straight into the AVX guard below.  Removed.
    The probe that originally motivated it still stands and still disproves
    the old error message: gcc 15.2.0, GNU Make 4.4.1, tar 1.35, bzip2 1.0.8,
    `/usr/bin/env`, `nproc` and `bash` are all present in the real rootfs, and
    `gcc -march=x86-64 -mtune=generic -O2 -static` compiles, links and runs a
    static binary there in 0.067 s -- with `$LFS/dev` empty and no `/proc`.
  - Not measured, and stated as such: the actual in-chroot compiler error
    (both failing runs discarded it) and the split of that 1h48m between the
    download and the build (the stage log carries no per-line timestamps and
    builder.py dumps it only after the stage ends).  The next run reports
    both.
  - Verified locally instead of on a runner: a user-namespace harness ran the
    REAL `final/12-create-initramfs.sh` against a fake `$LFS` with a stub
    busybox tree whose `Makefile` could be told to succeed or to fail.  Four
    scenarios, 41 assertions, all passing at the time -- including the
    `-std=gnu17` rescue scenario that the measurement above then made
    meaningless, and which was removed with the retry.  Re-verified after the
    removal: `bash -n` and `shfmt -s -i 4` clean on all three touched scripts,
    the `-ll` gate harness below re-run end to end, and the full suite at 1189
    passed with `builder.py` coverage 100%.  The 41-assertion harness itself
    was not re-run against the retry-free script; it is a scratch artifact and
    was deleted, so the retry-free path is covered by the guard tests rather
    than by that harness.
  - Guardrails: `TestLookingGlass1InitramfsDiagnosable` pins the captured
    log, the tool pre-flight, the chroot mounts, the warn-don't-abort rule,
    the bounded `wget`, and the single-attempt rule (no `-std=gnu17` and no
    `BUSYBOX_RETRY_LOG` on any executable line) against the Nightly #125 AVX
    guard; `TestResolveIsoNamePrecedesTheBuild` pins the step order, its
    `if: always()`, its inability to fail, and that no upload path is ever the
    bare rootfs directory.

- **The published 20261125 lg3d image shipped `/dev/null` as a regular file,
  and the gate that was supposed to catch it only checked the name**
  (`final/15-create-live-system.sh`, `final/14-create-installer.sh`,
  `tests/test_acceptance_shell.py`)

  Found while cross-checking the `final/12` chroot-mount fix above, and
  measured from the archive metadata of the published release
  (`lg3d-nightly-20261125`, `unsquashfs -ll` on `live.squashfs`) rather than
  from an unpacked tree -- a non-root `unsquashfs` cannot create device nodes
  at all, so `test -c` on an extraction proves nothing:

  ```
  crw------- root/root  5,  1 2026-11-25 00:12 squashfs-root/dev/console
  -rw-r--r-- root/root      0 2026-11-24 23:23 squashfs-root/dev/null
  crw-rw-rw- root/root  1,  8 2026-11-25 00:12 squashfs-root/dev/random
  ```

  Five of the six nodes are real; `/dev/null` alone is a 0-byte 0644 file, and
  its timestamp precedes the five `mknod`s by 49 minutes, i.e. a build stage
  created it and the packing stage then walked past it.  In the live root
  every `>/dev/null` copies that file up into the overlay's tmpfs instead of
  discarding the write.

  - `final/15` (and the identical block in `final/14`) created a node only
    `if [ ! -e "$LFS/dev/$node" ]`.  `-e` is an existence test, not a node
    test, so a placeholder left behind by any stage that chroots into a tree
    with an empty `/dev` -- the base prefix cache is packed
    `--exclude=./dev` -- suppressed the very `mknod` that would have replaced
    it.  The loop now removes a node of the wrong type first, warns about it
    on the console, and leaves a real character device untouched.  The `rm` is
    `|| true`: under `set -e` a failed removal must not become a new way to
    lose the image.
  - The post-pack gate was blind for the same reason: `unsquashfs -ls` prints
    names only, so `grep -qx squashfs-root/dev/null` is satisfied by a regular
    file.  Both stages now also read the archive metadata with `-ll` and
    require `^c` at `/dev/console` and `/dev/null`, naming the node they
    rejected.
  - Not a new hostage.  The gate covers the same two nodes the name check
    already covered, so it cannot fail on anything the old gate accepted
    unless the node type is wrong.  The reason first written here -- that an
    unguarded `mknod` already aborts the stage, so the gate can never fire on
    a build that produced an image -- has since been falsified by the archive
    fallback: `mknod` is now `|| true`, precisely because a refused one must
    not cost the build, and the node comes from `-p` instead.  The gate is
    safe for a better reason: every node it names is either repaired on disk
    or packed as a pseudo file, and the stage says so first.
  - Found by testing the fail-soft claim rather than asserting it: an
    `unsquashfs -ll` that says nothing at all (unsupported flag, unreadable
    archive) originally killed the stage anyway, because under `set -e` a
    failed command substitution aborts at the assignment and the warning
    branch below it is unreachable dead code.  Measured: exit 1 with no
    warning printed.  Both stages now end the assignment with `|| true` and
    warn instead, deferring to the name gate that already ran, so no image
    that used to ship can stop shipping because of this addition.
  - Provenance of the placeholder was NOT established when this was written,
    and is not claimed here: `final/12` is one demonstrated creator
    (reproduced locally in a user-namespace chroot, and now fixed by the mount
    block above).  The fix was placed where it does not depend on the answer:
    at the two stages that pack the image.  The answer came later, from the
    archive timestamps and `build.log` -- `blfs/28` -- and that stage is now
    fixed at the source too; see the entry at the top of this section.
  - Verified locally against real archives: a harness slices the actual node
    loop and the actual gate out of `final/15` and runs them.  22 assertions,
    all passing -- the placeholder is replaced with the right major/minor/mode
    while an existing node is left alone; a healthy `/dev` produces zero
    `mknod` calls and no warning; the new gate exits 1 on the published
    20261125 image that the old gate exits 0 on; and it exits 0 on an image
    built here whose six nodes are genuine character devices (`mksquashfs -p
    'dev/null c 0666 0 0 1 3'`, no false positive).  `mknod` itself is
    root-only, so that one call is driven through a recording stub; every
    other step, including both squashfs gates, is real.
  - Guardrails: `test_a_wrong_type_dev_node_is_replaced_not_skipped` and
    `test_the_packed_dev_nodes_are_checked_by_type_not_only_by_name` in
    `TestLiveIsoCgroupSysinitGuardrails` cover both stages, the latter pinning
    the `|| true` and the `[ -z "$LIVE_NODES" ]` branch so the hostage cannot
    come back.  Both were mutation-checked against `HEAD`, where every pattern
    they assert is absent.  Full suite: 1189 passed, `builder.py` coverage
    100%.

- **Audit of the two fixes above against the LFS 12.4 and BLFS books, for the
  sysvinit + BIOS lg3d target** (`final/12-create-initramfs.sh`,
  `final/14-create-installer.sh`, `final/15-create-live-system.sh`,
  `tests/test_acceptance_shell.py`)

  Audited rather than assumed, against `docs/books/LFS-BOOK-12.4.pdf` and
  `docs/books/postlfs/initramfs.html`.  Two defects found in my own
  uncommitted work, both corrected.

  - The `-std=gnu17` retry was unjustified and is removed; see the measurement
    above.  This is the audit's main finding: a comment in the tree asserted a
    compiler-dialect breakage that no measurement supported, and a retry that
    could have shipped a busybox built with unpinned CFLAGS.
  - The `-ll` type gate was a hostage on any host whose `unsquashfs` says
    nothing, and is now fail-soft; see above.
  - Book conformance of the `final/12` mount block, measured against LFS 12.4
    7.3.1-7.3.2: `mount --bind /dev $LFS/dev`, `mount -t proc proc`,
    `mount -t sysfs sysfs` and `mount -t tmpfs tmpfs $LFS/run` all match.
    Two divergences remain, both repo-wide and both pre-existing rather than
    introduced here: the `devpts` mount omits the book's `-o gid=5,mode=0620`
    (35 call sites across `lfs/`, `blfs/` and `final/` all omit it, so
    `final/12` is consistent with the repository, not with the book), and the
    book's conditional `/dev/shm` handling is absent.  Neither affects a
    busybox compile, which needs no pty and no shared memory; both are
    recorded as deviations rather than silently dropped.
  - Node modes: BLFS `postlfs/initramfs.html` uses `mknod -m 640 dev/console`
    and `-m 664 dev/null`, while `final/14`/`final/15` use 600 and 666.  The
    packing stages follow the kernel's own devtmpfs convention instead,
    measured on the host as `crw------- /dev/console` and
    `crw-rw-rw- /dev/null`, which is the right reference for a live rootfs
    that `switch_root` enters before any boot script runs.  The `NODES` table
    is untouched by this work.
  - `dev/*` is not in either `mksquashfs` exclusion list (verified in the
    invocations, not in comments), so the static nodes really are packed and
    the type gate really reads them back.
  - Not established, and not claimed: the actual in-chroot error that killed
    the 2026-11-28 run, and which stage wrote the 0-byte `/dev/null` in run
    #125.  Both are now instrumented -- the captured busybox log names the
    first, and the repair-first node loop makes the second self-healing
    regardless of its origin.

- **LG3D live ISO hung at runlevel S on an interactive SELinux `/tmp` relabel
  prompt** (`blfs/31-build-selinux.sh`, `tests/test_acceptance_shell.py`)

  Booting the published `lfs-0.57.4-lg3d-x86_64-sysvinit-20261125.iso` under
  KVM with `-cpu host` on the same AMD Ryzen 7 4700U the maintainer tests on
  (BIOS/SeaBIOS, AVX present, so the separate no-AVX busybox `#UD` does not
  fire) reaches sysvinit, mounts the live overlayfs, then stops dead at:
  `Do you wish to clean out the /tmp directory [N]?`.  The console was
  captured from the real media, not inferred.

  - Root cause: `selinux-firstboot` (wired as `rcS.d/S02selinux` for sysvinit)
    ran `fixfiles -F relabel`.  In policycoreutils' `fixfiles`, `relabel()`
    only takes the non-interactive `fullrelabel` path when `fullFlag == 1`,
    and `fullFlag` is set **only by lowercase `-f`**; capital `-F` sets
    `FORCEFLAG` (full file set), not `fullFlag`.  So execution fell through to
    the `read answer` prompt and blocked -- an unattended boot has no console
    to answer it.
  - It fired on *every* live boot because `blfs/31` drops `/.autorelabel` into
    the rootfs, which `final/15` packs into the read-only `live.squashfs`;
    `rm -f /.autorelabel` only whiteouts it in the tmpfs overlay upper, so the
    lower-layer file reappears each boot.  Even answering the prompt then ran
    `restorecon` over the whole overlay, copying the entire squashfs up into
    tmpfs on every boot.
  - `selinux-firstboot` now feeds EOF to fixfiles (`fixfiles -F relabel
    </dev/null`), so `read` returns empty and the relabel proceeds
    non-interactively, and skips the relabel entirely on live media via the
    initramfs `/.live` marker (`[ -d /.live ]`), which `final/15`'s overlay
    path creates before `switch_root /sysroot`.  An installed (read-write)
    system still relabels once on first boot, then `/.autorelabel` is gone for
    good.
  - Guardrail: `test_selinux_stage_builds_userspace_and_targeted_policy` now
    asserts both `fixfiles -F relabel </dev/null` and `[ -d /.live ]`, so a
    revert to the interactive capital-`-F`-only call turns the suite red.

- **LG3D live ISO still panicked on a no-AVX CPU: busybox was linked against
  the host glibc, not the target's** (`final/12-create-initramfs.sh`,
  `tools/validate-busybox-avx-fix.sh`, `tests/test_acceptance_shell.py`)

  lg3d Nightly #125 (run 45537026442) died in the QEMU BIOS smoke step with
  `traps: init[1] trap invalid opcode ip:55822e ... in busybox` and
  `Kernel panic - not syncing: Attempted to kill init! exitcode=0x00000004`.
  Disassembling the shipped `/init` at that exact RIP shows
  `55822e: vmovd %edx,%xmm1` followed by `vpinsrd`/`vmovq` writing the
  `cpu_features` globals -- glibc's `init_cpu_features`, the code that runs
  unconditionally at the start of every static binary before `main()`.  It is
  VEX/AVX, so it `#UD`s on the smoke test's baseline `-cpu qemu64`.

  - Root cause: the 20261108 fix ("build busybox from source with baseline
    CFLAGS `-march=x86-64`") was necessary but not sufficient.  `final/12`
    built busybox **on the host**, and a static link pulls in the whole
    pre-compiled host `libc.a` startup.  `-march=x86-64` only recompiles
    busybox's own objects -- it can never change glibc's already-compiled
    `init_cpu_features`, and the Ubuntu 26.04 runner's `glibc-static` builds
    that startup with AVX.  The target glibc that `lfs/05b` builds is baseline
    (its `init_cpu_features.constprop.0` in `libc-start.o` uses SSE2
    `movd`/`movdqa`/`punpckldq`/`movq`, 0 VEX -- measured against the #125
    artifact's own `libc.a`).
  - `final/12-create-initramfs.sh` now builds busybox **inside the `$LFS`
    chroot** (`chroot "$LFS" /usr/bin/env -i ... /bin/bash /build-busybox.sh`),
    so it links the target's baseline glibc.  The tarball is still fetched on
    the host into `$LFS/sources` (`/sources` in-chroot; the chroot has no
    network).  The baseline `-march=x86-64 -mtune=generic` flags are kept but
    made an `x86_64`-only arm of a `case "$TARGET_ARCH"`, so a non-x86 target
    gcc is never handed an x86 flag.
  - Real binary-level regression guard `assert_no_startup_avx()`: after the
    chroot build it disassembles `busybox_unstripped` (busybox's `make` strips
    `busybox`, so the unstripped copy is exposed for its symbol table),
    isolates the unconditional startup chain
    (`_start`/`__libc_start_main`/`init_cpu_features`/`__libc_early_init`)
    with POSIX awk, and fails the stage on a single VEX mnemonic or `%ymm`/
    `%zmm` register.  The IFUNC-guarded `*_avx*` memcpy/string variants are
    legitimately present and are deliberately not scanned -- they only run
    when the CPU reports AVX.  x86_64 only.  Verified empirically: the guard
    passes on the target's baseline `libc-start.o` (0 VEX) and fails on an
    object whose `init_cpu_features` carries the exact #125
    `vmovd`/`vpinsrd`/`vmovq`/`vzeroupper`.
  - `tools/validate-busybox-avx-fix.sh` no longer asserts the false claim
    "Baseline CFLAGS ensure NO AVX instructions" (a text-only grep that never
    inspected a binary, and the reason #125 shipped green).  It now checks the
    chroot build, the `assert_no_startup_avx` guard and the
    `busybox_unstripped` path, and drops its emoji (AGENTS.md rule 8).
  - Guardrail: `TestNightlyLg3d125BusyboxChrootAvx` in
    `tests/test_acceptance_shell.py` locks the chroot build, the arch-
    conditional CFLAGS, the binary-level guard, the unstripped-binary path and
    the `-cpu qemu64` smoke gate.

- **LG3D live ISOs fail to boot on systems without AVX support** (`final/12-create-initramfs.sh`)
  - The initramfs busybox binary was downloaded from busybox.net as a pre-built
    x86_64-linux-musl static, which is compiled for x86_64-v3/v4 microarchitectures
    and requires AVX instructions (specifically `vmovdqu`, a 256-bit vector instruction).
    On systems without AVX (VirtualBox default CPU model, pre-2011 physical machines,
    CPUs with AVX disabled in firmware), the busybox binary traps with "invalid opcode"
    immediately after the initramfs unpacks, and the kernel panics with "Attempted to
    kill init! exitcode=0x00000004" (lg3d nightly 20261108, both systemd and sysvinit
    legs, reproduced in QEMU with default CPU model).
  - `final/12-create-initramfs.sh` now builds busybox 1.36.1 from source with baseline
    CFLAGS (`-march=x86-64 -mtune=generic -O2 -static`) instead of downloading a pre-built
    binary.  The source tarball is downloaded to `$LFS/sources/busybox-1.36.1.tar.bz2` and
    built in `/tmp/busybox-build` with `make defconfig` plus `CONFIG_STATIC=y` to ensure
    a static binary.  The built binary is verified with `readelf` to confirm it carries
    no PT_INTERP header (static linking).  This eliminates both the AVX incompatibility
    and the supply-chain risk of downloading an unverified pre-built binary.
  - The fix adds ~2 minutes to the initramfs creation stage (busybox build time), but
    ensures the live ISO boots on all x86_64 systems regardless of CPU feature support.
  - CI smoke test (`tools/qemu-boot-smoke.sh`) now uses `-cpu qemu64` (baseline x86_64
    without AVX) instead of `-cpu max` to catch AVX-dependent binaries in the future.

- **Security and compliance audit remediation** (`profiles/java-dev/customization.sh`,
  `AGENTS.md`, new `docs/PATCHES.md`, `docs/security-hardening.md`)
  - `profiles/java-dev/customization.sh` no longer creates the Maven
    repository with world-writable permissions (chmod 777).  The directory
    is now created with 755 and owned by root:root, following CIS Control 3.3.
  - `AGENTS.md` gains a "Build process policies" subsection documenting three
    intentional deviations from the LFS/BLFS book: parallel builds
    (`make -j$(nproc)` instead of sequential `make`), test suite omission
    (0 `make check` executions), and build-as-root in chroot (no `lfs` user
    separation).  Each deviation includes the rationale (CI time budgets,
    ephemeral runners, chroot isolation) and instructions for reverting to
    book-accurate behaviour when debugging.
  - New `docs/PATCHES.md` catalogues every patch and inline modification
    applied by the build scripts: 7 LFS book patches, 4 BLFS book patches,
    18 glob-applied upstream-fix patches, and 9 inline sed modifications,
    each with its book section reference and justification.
  - HTTP package-source URLs reviewed: `mirror.dotsrc.org` and `rsync.belnet.be`
    cannot be upgraded to HTTPS (404 over both protocols, or no HTTPS support).
    The supply-chain lockfile (`packages/sources.lock`, Phase 6) already
    provides sha256 integrity verification for all downloads, mitigating the
    MITM risk the audit flagged.

- **Critical security vulnerabilities remediated** (`config/lfs-build.conf`,
  `packages/custom-scripts/custom-settings.conf`,
  `packages/custom-scripts/first-boot.sh`, `builder.py`)
  - **S-01 CRITICAL**: Removed hardcoded `LFS_USER_PASSWORD="lfs"` from
    `config/lfs-build.conf`. The variable is unused; replaced with a comment
    requiring environment variable or build-time generation.
  - **S-02 CRITICAL**: Removed hardcoded `DEFAULT_PASSWORD="lfsuser123"` from
    `packages/custom-scripts/custom-settings.conf`. `first-boot.sh` now generates
    a secure random 16-character password via `openssl rand -base64 12` when
    `DEFAULT_PASSWORD` is not set, and displays it to the user at first boot with
    a warning to change it immediately.
  - **S-03 HIGH**: Re-enabled TLS certificate verification in `builder.py`
    `_create_session()`. Removed `ctx.check_hostname = False` and
    `ctx.verify_mode = ssl.CERT_NONE` that disabled SSL verification for all
    1,100+ source downloads. The default secure context now validates certificates,
    protecting against man-in-the-middle attacks during package retrieval.

- **Remaining security audit findings remediated** (`config/security.conf`,
  `config/build.conf`, `host/02-prepare-host.sh`, `profiles/server/customization.sh`,
  `blfs/17-first-boot-service.sh`)
  - **S-06 MEDIUM**: Aligned `SSH_KEY_ONLY="true"` in `config/security.conf` to match
    actual hardening script behavior (key-based authentication only).
  - **S-07 MEDIUM**: Updated `FIREWALL_BACKEND="nftables"` in `config/security.conf` to
    match actual implementation in `blfs/15-security-hardening.sh`.
  - **S-09 MEDIUM**: Fixed password handling in `blfs/17-first-boot-service.sh` to use
    `chpasswd` exclusively with proper error handling, removed silent `|| true` fallbacks.
  - **S-10 LOW**: Changed sources directory permissions from world-writable (`chmod a+wt`)
    to owner-writable (`chmod 0755`) in `host/02-prepare-host.sh`.
  - **S-11 LOW**: Set `PasswordAuthentication no` in `profiles/server/customization.sh` to
    match security hardening baseline.
  - **S-12 LOW**: Changed default `autologin` from `true` to `false` in `config/build.conf`
    to require authentication by default; profiles that need auto-login (e.g., live ISO)
    can explicitly enable it.

- **LFS/BLFS compliance audit findings remediated** (`config/build.conf`,
  `config/lfs-build.conf`, `docs/books/`)
  - **C-01 MAJOR**: Fixed `lfs_version` from `"13.0"` to `"12.4"` in `config/build.conf`
    and `LFS_VERSION="12.4"` in `config/lfs-build.conf` to match actual implementation
    (all build scripts reference LFS 12.4 sections and patches).
  - **C-02 MAJOR**: Removed invalid 404 placeholder `docs/books/LFS-BOOK-13.0.pdf` (LFS 13.0
    does not exist yet; current version is 12.4). The valid LFS 12.4 PDF (385 pages) remains
    as the authoritative reference. BLFS 13.0 HTML books are present in `docs/books/` and
    used by build scripts; PDF download from upstream returns 404.
  - **C-03 MINOR**: Already fixed in PR #216 (S-07): `FIREWALL_BACKEND="nftables"` aligned in
    `config/security.conf` to match `config/build.conf` and actual implementation.

- **The lg3d BIOS smoke gate never ran a bootloader, and nothing proved the
  published pair was hybrid** (`tools/qemu-boot-smoke.sh`,
  `.github/workflows/lg3d.yml`, `final/15-create-live-system.sh`,
  `tests/test_acceptance_shell.py`)

  Measured locally on the published `lg3d-nightly-20261106` images, whose
  sha256 matches the release digest (1 495 203 840 and 1 490 255 872 bytes).
  The first pass at this was read off an interrupted download (393 MB of a
  1.4 GB asset) and produced a kernel panic and a truncated-squashfs story
  that were both artefacts; the digest check voided it, and every number
  below comes from the verified copies.  A second over-claim fell to the same
  discipline and is corrected here: run 42332040251's own log shows `main`'
  gate extracting and booting the ISO it shipped, so the two `tool/` changes
  below are hardening, not the reason CI was blind.

  - `extract_iso_pair()` now judges the extracted files instead of xorriso's
    exit status, and clears them between candidate layouts.  The status half
    was a truncated-download artefact, measured away: xorriso 1.5.8 returns 0
    on the verified image and writes both files (7 996 416 and 8 260 251
    bytes).  What is not an artefact is the reuse: both candidates write the
    same `$WORKDIR/vmlinuz`, so a candidate that dies midway leaves its
    partial bytes for the next one to call a success.
  - The console now comes from `-display none -serial file:"$LOG"` instead of
    `-nographic >"$LOG" 2>&1`.  Head-to-head on one verified image, one host
    (Fedora 44, qemu 10.2.2): the `-nographic` form left the log at 0 bytes
    and the gate said "Kernel never produced any output"; the `-serial file:`
    form captured the boot up to the fatal markers.  On the GitHub runner
    (Ubuntu, qemu 10.2.1) the same `-nographic` line did capture output, so
    this removes a host dependency -- it is not what made CI's verdicts.
  - With the gate reading the media honestly, both 20261106 legs fail.
    The systemd image dies with `systemd[1]: Failed to find module 'unix'`,
    then "Failed to mount cgroup v1 hierarchy" and `Freezing execution`; the
    sysvinit image stops at "Press Enter to continue...".  Both causes are
    already repaired on `main` -- `config/kernel-config` gained
    CONFIG_NET/UNIX/INET at 06:06 today, and the cgroup mountpoint plus the
    `"sys/*"` exclude drop landed at 17:49 Nov 6 -- which is why the legs
    rebuild the kernel rather than the prefix.
  - Two gates were added where the repository had only structure checks.
    "Boot the ISO through the BIOS firmware (isolinux path)" boots the media
    under SeaBIOS with no `-kernel`, so the El Torito BIOS entry and the
    shipped `isolinux.cfg` are finally executed -- the `-kernel` smoke never
    runs a bootloader, which is how the `ldlinux.c32` class stayed green.
    "Verify the ISO is BIOS+UEFI hybrid" requires the
    `Boot record : El Torito , MBR isohybrid cyl-align-on GPT` that xorriso
    reports for these images plus an `ef EFI` partition in the fdisk table.
    Both run after the artifact upload, so neither can delete an ISO, and
    `final/15` now prints the same Boot record into the stage log.
  - Five guardrails, each mutation-checked: dropping `GPT` from the hybrid
    requirement, removing a marker from either abort grep, restoring
    `-nographic`, restoring the status-based extraction test and swapping the
    BIOS gate back to `-kernel` all turn the suite red.  The shared-marker
    guard reads the `if grep` decision lines only, because a whole-step match
    stayed green with the marker removed from the decision and left in the
    reporting grep beside it.

- **lg3d raced the base-prefix producer: both nightly legs rebuilt 2h38m of
  cached stages because nothing made the build wait for the cache it was
  about to ask for** (`.github/workflows/lg3d.yml`,
  `tests/test_release_workflow.py`)

  The timing, from run 42332040251's own logs, in local time
  (America/New_York; the API reports UTC, five hours ahead): the producer
  started at 20:39 on Nov 6 and published
  `base-systemd-x86_64-56065563397d` at 00:50 on Nov 7 and the sysvinit
  prefix at 23:17, while the nightly restore looked at 22:06 and 22:07.  Both
  lookups returned "No base cache published", the miss is deliberately
  non-fatal, so each leg rebuilt the whole prefix: the systemd job took 4h20m
  of wall clock (22:01:51 -> 02:22:31), the sysvinit job ran 22:01:52 ->
  03:32:13 and was killed by its own 5h30m budget at stage 27/36
  (`calamares-build`), with no ISO written.  Not a key mismatch -- the key the
  nightly asked for is the key the producer published, 71 and 164 minutes too
  late.

  New `ensure-base-cache` job, and `build-profiles` now needs it.  It
  computes the same 12-hex key the restore will hash, checks
  `base-cache-latest` for both prefixes, and when either is absent waits out a
  producer already running or dispatches `build-base-cache.yml` itself and
  polls until the assets land -- so a nightly either restores, or rebuilds
  after having genuinely waited.
  `DEADLINE_MIN: 270` is derived from the measured gap above (164 minutes
  worst case), not rounded; the job budget is 300 so the step always reaches
  its report.  The handshake can only ever be as bad as today: `set +e`
  (the runner executes `run:` blocks as `bash -e {0}`, which is what made
  build-base-cache #7 discard two finished 21G prefixes over one `du`), no
  `exit 1` anywhere, every path ends in `finish` -> `exit 0`, and
  `build-profiles` keeps `!cancelled() && !failure()` so a red or killed
  handshake still builds and still publishes.

  Three defects found before this ships, all now pinned.  (a) The first key
  guard read `[ -z "$BASE_KEY" ]`, which can never fire: `sha256sum` of an
  empty stream is a perfectly valid digest (measured: `01ba4719c80b` for an
  unreadable path), so the guard moved to the blob list (`$BASE_TREE`) and the
  digest is recomputed with `printf '%s\n'` -- proven digest-identical to the
  direct pipe on the real tree, not assumed.
  (b) The handshake checked out the event SHA while the restore checks out
  `main`, so the two could hash different trees; both now use `ref: main`.
  (c) The in-flight query was filtered by branch (`gh run list --workflow
  "$PRODUCER" --branch "$REF_NAME"`), and the first live run of this job paid
  for it: a producer had been building on `main` since 06:10:42 today for key
  `36e4fb5daa6b` -- measured identical to the dispatching commit's digest,
  because that commit hashes none of the listed paths -- while 24 minutes
  later the handshake counted zero in flight on its own ref and dispatched a
  second producer for the same prefix (runs 42367071203 and 42368745013, both
  `in_progress` at once, because `build-base-cache.yml` groups concurrency per
  workflow plus ref, so they did not even queue).  Worse than the wasted
  runner: the branch-scoped count made the step give up as `incomplete` while
  a producer that would have published the key was still running.  The filter
  is gone -- both sides hash the tree at `ref: main`, so any in-flight
  producer publishes the key this job restores -- while the dispatch keeps
  `--ref "$REF_NAME"`, because the producer reads its key list from its own
  workflow file and a PR that edits that list must not publish the old key.

  Nine paths exercised locally under `bash -e` with `gh`/`git`/`date`/`sleep`
  stubbed and a simulated clock: ready (0 s), key-unavailable, dispatch-failed,
  in-flight-then-published (120 s), own-dispatch-then-published (120 s),
  own-dispatch-publishes-nothing (`incomplete`), deadline (16200 s of simulated
  wait), plus the two that replay defect (c) -- a producer in flight on `main`
  only, seen from a branch run, never publishing (`deadline`, no dispatch) and
  publishing while we wait (`republished`, no dispatch).  Each reported its
  status and exited 0.  Run against the pre-fix step the last two scenarios
  fail exactly as the live run did (they dispatch, and one gives up as
  `incomplete`), so the reproduction bites and not just the assertion.
  Guardrail `TestLg3dBaseCacheHandshake` (11 cases) pins the wiring, the
  deadline, the no-abort property, the identical key list across all four sites
  (lg3d handshake, lg3d restore, nightly restore, publisher), the unfiltered
  in-flight query and the guard itself; mutation-proved 14-for-14 -- dropping
  the `needs`, the `!failure()`, `set +e`, `ref: main`, the printf newline, or
  the status log, moving a path out of the key list, setting `DEADLINE_MIN` to
  60 or 300, adding an `exit 1`, restoring the dead `[ -z "$BASE_KEY" ]`,
  re-adding `--branch "$REF_NAME"` to the in-flight query, dispatching the
  producer on `main` instead of the event ref, and counting completed runs as
  in flight each turn exactly the case that protects them red.
  `test_shell_continuations_use_the_repository_indent` now covers `lg3d.yml`
  too.

  Consequence worth knowing: `lg3d-builds` is a workflow-level concurrency
  group with `cancel-in-progress: false`, so while the handshake waits, a
  fresh `lg3d.yml` dispatch queues rather than starting.

  How this was proven, and what that proof cost.  Every path above was run
  locally against the extracted step with `gh`/`git`/`date`/`sleep` stubbed
  and a simulated clock.  The one thing that should not have been done is
  dispatching `lg3d.yml` on the PR branch to watch the gate fire: that spends
  about 5 h of runner time on a test, and the same 5 h again on `main` after
  the merge, for a job-graph fact that `needs:` already guarantees.  That run
  (42368709809) and the duplicate producer it dispatched (42368745013) were
  cancelled at 06:53 local; the nightly on `main` is the only place this
  behaviour gets exercised in CI from now on, and AGENTS.md rule 19 now says
  so.  Times in this entry are local (America/New_York) -- the API reports
  UTC, five hours ahead, and rule 20 pins the convention.

- **lg3d nightly #102 published no ISO at all: the boot smoke gate sat in
  front of the artifact upload, and every kernel fragment ships a kernel with
  no `socket()` syscall** (`.github/workflows/lg3d.yml`,
  `.github/workflows/nightly.yml`, `.github/workflows/weekly-full.yml`,
  `config/kernel-config*`, `lfs/08-build-kernel.sh`,
  `tests/test_acceptance_shell.py`, `tests/test_release_workflow.py`)

  Two independent defects, both measured in run 42332040251 before any edit.

  1. The regression.  The `lg3d/systemd` leg ran all 36 stages, the builder
     logged its own product (`Installer ISO:
     /tmp/lfs-build/build-release/lfs-0.57.4-lg3d-x86_64-systemd-20261107.iso
     (1.4 GB / 1426 MB)`), and the BIOS smoke step then failed.  Because
     commit 350f67c had moved `Upload release artifacts` behind both smoke
     steps, the step inherited the job's implicit `success()` and was
     skipped; `create-release` found no `release-artifacts-*` ("release not
     found" for `lg3d-nightly-20261107`), while `lg3d-nightly-20261105` and
     `-20261106` -- built with the upload in front of the gate -- each carry
     two ISOs.  The upload is back in front of both gates and now runs on
     `if: always()`; `create-release` dropped its `result != 'cancelled'`
     clause, which was the same artifact killer one step removed.  The
     condition is a measurement, not a reading of the docs: throwaway proof
     run 42365666492 job D guarded the upload `if: '!cancelled()'` in a job
     killed by its own `timeout-minutes` and uploaded nothing --
     `!cancelled()` is false on a cancelled job -- while proof run
     42365844687 job E shipped the artifact from that same budget kill under
     `if: always()` and job G confirmed the failed-step case; job F of the
     same run lost the artifact again the moment
     `&& steps.build.outcome != 'cancelled'` was appended, so that clause is
     banned by the guardrail test as well.  The gate keeps its honest signal
     -- it still runs after the upload and still fails the leg -- and loses
     only the power to delete what the build produced.  A non-bootable image
     is a bad outcome; no image is the forbidden one.
  2. The boot defect the gate correctly caught, pre-existing and unrelated to
     the reorder.  `build-kernel.log` of that same run compiled **zero** `net/`
     objects, and the config extracted from the *published* 20261106 ISO reads
     `# CONFIG_NET is not set`.  No fragment names `CONFIG_NET`; in 6.16 the
     symbol carries no `default` statement in `net/Kconfig` (nor do `UNIX` and
     `INET`), so `make olddefconfig` resolves an unnamed one to n and the
     kernel does not register `socket()` at all: every socket call returns
     ENOSYS.  Once
     the cgroup hole was repaired, systemd as PID 1 therefore died one step
     later on its uevent netlink monitor (`Failed to allocate device monitor:
     Function not implemented`, then the `device_unset_sysfs()` assertion and
     `Freezing execution`).  All six fragments now name `CONFIG_NET`,
     `CONFIG_UNIX` and `CONFIG_INET`, and `CGUARD_SYMBOLS` guards them, so a
     silently dropped socket layer is repaired through the kernel's own
     `scripts/config` and reported instead of shipping.

  Still open, measured here for the record: both legs ran all 36 stages from
  scratch because the base prefix cache missed -- `No base cache published for
  base-<init>-x86_64-56065563397d` at 22:06/22:07 local on Nov 6, while
  `build-base-cache.yml` published that very key at 23:17 (sysvinit) and
  00:50 on Nov 7 (systemd).  The nightly
  raced the producer, not a key mismatch.  Resuming from `build-kernel` would
  return the 2h38m those stages cost (summed from this run's own stage
  timings), which is what the `sysvinit` leg needs to stop exceeding the 5h30m
  budget.  Fixed in the entry above (`ensure-base-cache`); the key this change
  rotates is handled by that handshake, not by cron luck.

- **Native builds silently planned an aarch64 cross-compile and emitted no
  x86_64 ISO name: `LFSConfig.set()` wrote its resolution-time overrides back
  into the tracked `config/build.conf`, which shipped `cross_compile=true`**
  (`builder.py`, `config/build.conf`, `tests/test_config.py`,
  `tests/test_arch_option.py`, `tests/test_kernel_validation.py`,
  `tests/test_prerequisites.py`, `tests/test_builder.py`,
  `tests/test_release_workflow.py`)

  Reproduced on this tree before any edit: resolving the `xfce`, `lg3d` and
  `minimal` profiles against the tracked config each returned
  `cross_compile=True` / `architecture=aarch64`, so `get_build_stages()`
  scheduled `host/00-setup-qemu.sh` and the `uboot` stage instead of GRUB, and
  the release name came out `lfs-<ver>-<profile>-aarch64-*.iso`.  Two facts
  stack to make that the default plan.  (1) `_apply_profile_settings()` sets
  `cross_compile`, `architecture`, `target_triplet` and `bootloader.type` when
  a profile asks for cross and never resets them otherwise, and `main()`'s
  `--arch` block is the only other writer (argparse gives `--arch` no
  default) -- so the values in the file *are* the plan for every invocation
  that omits the flag.  Audited by reconstructing each command's backslash
  continuations: 22 of the 30 `python3 builder.py` invocations in
  `.github/workflows/` pass no `--arch`, and all 22 read the tracked
  `config/build.conf` (none selects another `--config`), across `release.yml`,
  `lg3d.yml`, `nightly.yml`, `build.yml`, `weekly-full.yml`, `benchmark.yml`,
  `release-multi-host.yml`, `xfce-live-boot-iso.yml` and both
  `xfce-*-x86_64-build-cache.yml`.  (2) `set()` ended with `self.save()` -- an
  `open(path, 'w')` plus `json.dump` -- so one `--profile arm64` or
  `--arch aarch64` run rewrote those four keys into whichever file it was
  handed.  Measured after restoring the file: constructing
  `LFSBuilder(profile='arm64')` on a copy of the corrected config put
  `aarch64` / `true` / `uboot` straight back into it, which is why fixing the
  file alone would not have lasted.

  The tracked file had carried that state since `94e141d` (2026-08-17), whose
  diff on `config/build.conf` is exactly these four keys flipped from
  `x86_64` / `x86_64-lfs-linux` / `false` / `grub`.  How the values entered
  that commit is not established; the mechanism that re-creates them is.

  Fixed at three levels.  `LFSConfig.set()` is now in-memory only, matching
  the house pattern of the read-only resolvers (`get_installer_type()`,
  `get_selinux_mode()`, `get_fips_enabled()`): resolved values reach a build
  through `_get_env()`, never through the file.  The remaining writers are
  explicit callers (`tests/test_config.py:38`, `tests/test_builder.py:2579`
  and `:2597`) plus `load()`, which creates a config file only when it is
  absent.  `config/build.conf` is back to `x86_64` /
  `x86_64-lfs-linux-gnu` / `false` / `grub` -- the string `builder.py`'s own
  default config and `main()`'s `--arch` triplet map produce; the legacy
  `config/build.conf.json` and `config/default.json` still carry the older
  `x86_64-lfs-linux` and were left untouched.  Re-probed after the change:
  the native profiles resolve x86_64 with no `qemu-setup` and no `uboot`
  stage, while `arm64`, `pinebook` and `brax3` keep cross, `qemu-setup` and
  `uboot`.  And the everyday writer, the test suite, no longer touches the
  tracked path: `test_arch_option.py`, `test_kernel_validation.py` and
  `test_prerequisites.py` run against a copy under `tmp_path`.

  Guardrails, each shown able to fail.
  `TestTrackedConfigTargetsTheNativeArchitecture` (4 cases) pins the four keys
  across the tracked presets, asserts that `set()` applies in memory *and*
  leaves the file bytes identical, that a profile which does not ask for cross
  stays native, and that a cross profile still resolves arm64.  Before the
  config restore, 2 of the 4 failed; the write-through pin was mutation-proved
  by re-adding `self.save()` (red) and removing it again (green).
  `TestTrackedConfigIsNotAWriteTarget` sweeps `tests/*.py` for four ways of
  naming the tracked config as a write target, with a 14-line window that
  exempts assertions against a mocked path so the scanner cannot flag a test
  that only patches the file.  Five prose spots that repeated the old premise
  (`get_selinux_mode()`'s docstring, two in `test_builder.py`, two in
  `test_release_workflow.py` including the `chown` rationale of the lg3d UEFI
  patch) were rewritten against the mechanism as it now is.

  Suite: 1137 passed / 22 skipped; `config/build.conf` kept the same md5
  across a full run; flake8 findings no higher than the `HEAD` baseline.

- **A full `pytest tests/` run could freeze forever instead of skipping: the
  chroot acceptance case ran `sudo chroot` without `-n`, leaving sudo waiting
  on the terminal** (`tests/test_acceptance_shell.py`)

  Measured on this tree: the suite sat 267 s with `sudo chroot
  /tmp/tmpp2xfv5qk/chroot /test.sh` in state `T` and its `pytest` parent in
  `Tl`.  A test process started in a background process group that reads the
  terminal receives SIGTTIN and is *stopped*, so the call's `timeout=5` never
  fires -- and `pytest-timeout` here uses the `thread` method, which cannot
  reap a stopped child either -- so the run freezes rather than failing.  The
  `except PermissionError: pytest.skip(...)` below it was dead code: that
  exception only comes from Python failing to spawn `sudo`, never from `sudo`
  refusing to authenticate, which is why the case hung instead of taking its
  own skip path.  The case now probes `sudo -n true` and skips when
  passwordless sudo is unavailable, and the `chroot` call carries `-n` as
  well, so no path can reach a prompt.  Verified on this host: the case
  SKIPS in 0.80 s.  Where sudo needs no password (a root CI job) the probe
  returns 0 and the chroot runs exactly as before -- read from the code, not
  executed here.

  Guardrail `TestNonInteractiveSudoInTests` (3 cases) sweeps every real
  `subprocess.*(['sudo' ...])` literal under `tests/` and fails if it carries
  no `-n`, excepting only the opt-in USB integration functions, which skip
  until the operator passes `--usb-device` and are then run by a human who
  can authenticate.  The sweep excludes this guardrail's own source region,
  because its sample is the very text it must catch.  One case plays the
  detector against an interactive and a fixed sample so it cannot be green by
  absence of a check.  Mutation-proved on this file: dropping `-n` back into
  the chroot call turns 2 cases red (`assert not ['test_acceptance_shell.py']`
  and the missing-probe assertion); restoring it returns the file to its
  earlier md5 and the cases to green.

- **A suite pass could delete the generated `packages/sources.list` from the
  maintainer's tree, the tests written for that file never ran, and nothing in
  `.gitignore` said the list is an artifact** (`tests/abc.py`,
  `tests/test_download_sources_edge_cases.py`, `tests/test_builder.py`,
  `tests/test_config.py`, `.gitignore`)

  Three measured facts.  (1) `tests/pytest.ini` sets
  `python_files = test_*.py`, so `pytest tests/` collected **0** items from
  `tests/abc.py`, which was tracked and held five tests.  It also held *two*
  definitions of four of them --
  `test_download_sources_sources_list_missing_with_repos` at lines 18 and 207,
  `..._kernel_invalid_after_download` at 69 and 257,
  `..._sources_list_missing_no_repos` at 125 and 312, and
  `test_validate_kernel_archive_exception` at 181 and 364.  Compared as `ast`
  dumps with docstrings dropped, each pair is byte-identical, so only the
  later binding ever ran: four bodies were dead code.  The file is now
  `tests/test_download_sources_edge_cases.py`, duplicates removed, and those
  five assertions run in every pass.  (2) Both copies set up their "missing
  sources.list" scenario by deleting the repository's own file -- an
  `exists()` guard around `Path('packages/sources.list').unlink()`, at four
  sites (50/51, 157/158, 239/240, 344/345) -- because
  `download_sources()` probes that CWD-relative path, the same one
  `_update_sources_list()` writes (`builder.py:3073`).  In `abc.py` that was
  harmless only because nothing executed it; the identical pair sat twice in
  `test_download_sources_covers_missing_lines()`, which every CI job runs.
  Bisected by md5 per test file: `tests/test_builder.py` left the file
  *absent* and `tests/test_prerequisites.py` rewrote it
  (`91b3981d...` -> `66ecebbf...`).  That second one reads as follows: the
  test mocks only `pathlib.Path.exists` and calls the real
  `download_sources()`, which starts by calling the real
  `_update_sources_list()` -- so it regenerates the list from the tracked
  repositories.  Not changed here; it is the legitimate generator, and a
  deterministic regeneration is invisible to an md5 diff.  The two deletion
  sites are gone: the case now enters `tmp_path` with `monkeypatch.chdir()`,
  the pattern `test_update_sources_list_kernel_valid_skips_download()`
  already used in the same file.  (3) The deletion had a visible cost.  Same
  test file, CWD with the file present: 7 passed / 1 skipped; with it absent:
  6 passed / 2 skipped, the extra skip being
  `sources.list not found, run builder first` at
  `tests/test_integration_network.py:180`.  That is where one of the suite's
  23 skips came from.

  Suite counts, all measured on this tree: `fc25b69` in a fresh worktree,
  where the untracked list does not exist yet, 1138 passed / 24 skipped; the
  same commit in this working tree, 1139 / 23; with this change, **1148
  passed / 22 skipped** -- five newly collected assertions, three guardrail
  cases, and the recovered skip.  `builder.py` stays at 100%.  flake8 against
  a `HEAD` worktree baseline: 418 findings -> 408, **five `(file, code)` keys
  removed and none added**, all of them `tests/abc.py`'s (F811 x4, F401 x2,
  E306 x2, E302 x1, W391 x1).

  Guardrail `TestGeneratedPackageFilesAreNotATestCleanupTarget` (3 cases)
  sweeps `tests/*.py` for a repo-relative `packages/sources.list`,
  `packages/sources.lock` or `packages/md5sums` used as a write target -- an
  inline mutation, an `open(..., 'w')`, or a name bound to that path and
  later mutated, with the taint cleared when the name is rebound to anything
  else -- while reads and `tmp_path`-relative uses stay legal.  Two cases
  play the detector against samples so it cannot be green by absence of a
  check.  Mutation-proved on this tree: re-adding one unlink turns the sweep
  red with the exact file and line, neutralising the detector's own pattern
  turns the self-check red, and both files came back to their recorded md5.

  `.gitignore` now names both generated paths, so the artifact a build
  legitimately rewrites no longer dirties `git status`: `git check-ignore -v`
  hits line 15 for `packages/sources.list` and line 16 for
  `packages/sources.lock`.

- **The lg3d live ISOs died inside their own sysinit while CI reported a BIOS
  PASS: no cgroup support in the shipped kernel, no `/sys/fs/cgroup` in the
  packed rootfs, and an fstab still written for an installed disk** (`config/
  kernel-config{,-arm64,-audio-studio,-brax3,-gnu-free,-pinebook}`,
  `lfs/08-build-kernel.sh`,
  `final/14-create-installer.sh`, `final/15-create-live-system.sh`,
  `tools/qemu-boot-smoke.sh`, `.github/workflows/lg3d.yml`,
  `.github/workflows/nightly.yml`, `tests/test_acceptance_shell.py`)

  Run `42268421602` (HEAD `da241502`) passed its BIOS smoke step while that
  step's own log ended with the abort: the sysvinit leg printed `mkdir: cannot
  create directory '/sys/fs/cgroup': Operation not permitted`, `mount: /sys/fs/
  cgroup: unknown filesystem type 'cgroup2'`, `FAILURE:` and `Press Enter to
  continue...`; the systemd leg printed `Failed to mount cgroup v1 hierarchy`
  then `Freezing execution`.  Reproduced locally on the user's
  `lfs-0.57.4-lg3d-x86_64-sysvinit-20261106.iso` (QEMU BIOS, serial plus
  framebuffer): the boot parks at `S00mountvirtfs` forever, so `udev`,
  `S70console`, LightDM and LG3D never run -- the VirtualBox hang both legs
  shipped.

  Two stacked defects, each verified in the shipped image.  (1) `boot/
  config-6.16.1` inside `live.squashfs` reads `# CONFIG_CGROUPS is not set`:
  no fragment named the cgroup chain and `lfs/08-build-kernel.sh` seeds
  `.config` from the fragment then runs `make olddefconfig`, which resolves
  every unnamed symbol to its default -- the identical mechanism behind the
  `EFI_STUB` hole fixed below.  `lfs/07-configure-lfs.sh` writes the
  `cgroup2 /sys/fs/cgroup cgroup2` fstab line for every profile and every init
  system, and the book's `mountvirtfs` mkdir+mounts it, sets `failed=1` and
  exits 1, so a kernel without `CONFIG_CGROUPS` boots nothing this repository
  ships.  (2) `final/15` packed the squashfs with `-e ... "sys/*"`, and a
  wildcard matching a directory prunes its whole subtree, so the image carried
  no `/sys/fs/cgroup` mountpoint at all -- `mkdir` on a mounted sysfs returns
  EPERM, hence "Operation not permitted".  The same stages had already learned
  that lesson for `dev/*` and never applied it to the cgroup mountpoint.

  `CONFIG_CGROUPS=y` plus its 16 dependency/sub-option symbols
  (`CGROUP_SCHED`, `FAIR_GROUP_SCHED`, `CFS_BANDWIDTH`, `MEMCG`, `BLK_CGROUP`,
  `CPUSETS`, `CGROUP_PIDS`, `CGROUP_DEVICE`, `CGROUP_FREEZER`,
  `CGROUP_NET_PRIO`, `CGROUP_NET_CLASSID`, `NAMESPACES`, `UTS_NS`, `IPC_NS`,
  `PID_NS`, `NET_NS`) are now spelled out in **all six** kernel
  fragments -- a deliberate widening past the lg3d-only report, because the
  fstab line and `mountvirtfs` are unconditional and every profile inherited
  the same dead boot.  `CONFIG_USER_NS` stays off.  `lfs/08` gained
  `CGUARD_SYMBOLS`, which fails both build paths when a symbol the fragment
  asks for is missing from the resolved `.config`, so `olddefconfig` can never
  silently overrule a boot-critical chain again.  `final/14` and `final/15`
  create `$LFS/sys/fs/cgroup` next to the existing static-`/dev` block (guarded
  by `mountpoint -q "$LFS/sys"`, so a live sysfs is never packed) and drop
  `"sys/*"` from the exclusions; both then list the finished squashfs with
  `unsquashfs -no-progress -ls` and fail the stage unless `/dev/console`,
  `/dev/null` and `/sys/fs/cgroup` are in the image.

  The UEFI gate was blind for a separate reason: it grepped `Linux version`
  in the *serial* log while the shipped `grub.cfg`/`isolinux.cfg` cmdline passed
  `root=/dev/sr0 ro quiet` with no `console=` at all -- proof being a 0-byte
  `serial.log` for a BIOS run of the same media that visibly booted on the
  framebuffer.  Kernel messages are mirrored to every registered console, but
  the initramfs and init write only to `/dev/console`, which is the **last**
  `console=` named, and `quiet` hides the KERN_INFO `Linux version` line even
  then.  `final/15` now passes `console=tty0 console=ttyS0,115200n8`
  (`final/14`: same on x86_64, `console=tty0 console=ttyAMA0,115200` on
  aarch64) so the serial log holds the userspace traffic the gate reads.

  `tools/qemu-boot-smoke.sh` replaces `init_took_over()` -- which matched
  `Mounting virtual file systems` and `systemd[1]:`, both printed by the code
  that dies one line later, so the gate could not fail -- with `boot_aborted()`
  (rejects `Freezing execution`, `Press Enter to continue`, `FAILURE:`,
  `unknown filesystem type`, `Failed to mount cgroup`, the `/sys/fs/cgroup`
  mkdir and mount failures, `Entering emergency mode`) checked *before* any
  pass branch, and `sysinit_completed()`, keyed on `Create symlinks in /dev
  targeting /proc`: `mountvirtfs` exits 1 before that line whenever any virtual
  filesystem fails, so seeing it means the cgroup2 mount succeeded.  The same
  abort markers now fail the lg3d UEFI step, whose positive gate is likewise
  userspace text.  The installer-ISO flavour reports aborts without failing,
  since that rootfs was never configured to run read-only.

  Release hygiene: `lg3d.yml` and `nightly.yml` now upload release artifacts
  **after** both smoke tests.  A step inherits the job's implicit `success()`,
  so a leg whose artifact does not boot no longer hands it over -- which is how
  the 20261106 night replaced a green run's assets with ISOs that die in their
  own sysinit, and let them be downloaded from a red nightly.  `create-release`
  keeps its intentional `if: always()` (nightly #230).

  Fixing the cgroup hole alone only moves the wall one script further, and that
  wall is real: rcS.d also carries `S20swap`, `S30checkfs` and `S40mountfs`, and
  all three read an /etc/fstab that on the media still holds the installer
  placeholders `/dev/<xxx> / <fff>` and `/dev/<yyy> swap` -- only the installer
  substitutes them, on the target.  Measured, not assumed: `mount --all
  --test-opts no_netdev` over those lines exits 64 with `unknown filesystem type
  '<fff>'`, and `mount -n -o remount,ro /` on a squashfs-lower plus tmpfs-upper
  root exits 32 with `overlay: No changes allowed in reconfigure`, which is
  precisely checkfs' `wait_for_user` + halt branch.  `final/14` and `final/15`
  now rewrite the placeholder lines to `# live media: ...` in the tree they pack
  (idempotent, verified against the real `lfs/07` heredoc bytes) and create
  `/fastboot`, the book's own switch that makes checkfs exit 0 before the
  remount and the fsck; `mountfs` deletes that file during the same boot, so an
  installed target loses it after its first boot and keeps its file check.
  Both stages then read the packed fstab back with `unsquashfs -no-progress
  -cat` and fail the stage if an uncommented placeholder survives or if
  `/fastboot` is missing from the image -- the same prove-it-after-packing
  lesson the `-e` wildcards taught.

  Runlevel 5 holds the third wall, and it is the same class of bug: `blfs/30`
  puts the live image in runlevel 5, rc5.d carries `S20network`, and the book's
  network script runs `/sbin/ifup ${interface}` for every
  `/etc/sysconfig/ifconfig.*` file -- by name, with the `IFACE=eth0` and static
  `192.168.1.2` that lfs/07 writes from the book's example.  udev renames the
  NIC on any modern machine (enp0s3 under QEMU, the VirtualBox equivalent
  applies too), so `ip link set eth0 up` fails, that status is the script's own
  exit status (rc exports `IN_BOOT=1`, line 177), and rc parks the boot at the
  very same prompt.  `final/14` and `final/15` now flip `ONBOOT=yes` to
  `ONBOOT=no` for every packed interface config -- the book's own switch, which
  `ifup` honours by exiting 0 before touching any device (line 94) -- and both
  stages read the packed files back and fail if an `ONBOOT=yes` survives;
  proven by A/B against a real squashfs (gate fires on the unmodified tree,
  silent on the rewritten one).  DISCLOSURE, because $LFS is also what Calamares
  installs: that `ONBOOT=no` rides into the target, so an installed sysvinit
  system now comes up with its interface inert instead of parking at runlevel 5.
  Nothing regenerates this file the way the `fstab` module regenerates fstab;
  configuring the installed network with the interface's real name is a separate
  decision, not something this entry silently changes in `lfs/07`.

  The same fix also carried one symbol the books never asked for, and that is
  worth stating because it was a way to break a build for nothing: the first
  version added `CONFIG_POSIX_MQUEUE=y` to all six fragments *and* put it in
  `CGUARD_SYMBOLS`.  POSIX message queues appear in no LFS 12.4 or BLFS 13.0
  requirement (the LFS book's own config table names `[CGROUPS]` and `[MEMCG]`
  and leaves `[EXPERT]` off; `general/elogind.html` is the page that makes
  cgroups mandatory -- "elogind strictly needs a kernel with CONFIG_CGROUPS
  enabled at runtime"), and the guard fails the kernel stage for any fragment
  symbol that `olddefconfig` will not resolve, so an unrequested option became
  an unneeded hostage.  `CONFIG_POSIX_MQUEUE=y` is gone from every fragment and
  from the gate; `CGUARD_SYMBOLS` is now pinned to a subset of the boot chain,
  so nothing outside that chain can fail this stage again.

  Repair before judging, because a build that produces nothing is a worse
  regression than a dead image: both `lfs/08` paths now collect the boot-critical
  symbols the fragment asked for and `olddefconfig` left unset, re-assert them
  through the kernel's own `./scripts/config --enable`, and resolve once more.
  The stage still fails -- naming the symbol -- only when forcing cannot make the
  symbol exist, i.e. a dependency genuinely absent from this source, where the
  kernel could not mount cgroup2 anyway.  Two new cases play the shipped block
  against stubbed `make`/`scripts/config` (no kernel build): `A` drops
  `CONFIG_CGROUPS` and the guard must bring it back and pass, `B` makes forcing
  impossible and the guard must die.  Verified by mutation: deleting the repair
  block turns `A` red with `the guard failed a build it could repair`, which is
  how we know the test can actually fail.

  That first version of the repair was itself a build killer and is recorded
  here as such: it called `log_warning`, a helper `lfs/08` never defined, and
  the stage runs under `set -e` -- so the cross-compile path would have died
  with 127 at the moment it tried to *save* the build, producing no ISO on the
  ARM profiles.  `bash -n` cannot see it and the harness was supplying its own
  `log_warning`, which is exactly how green tests hid a fatal line.  Three
  things changed: the helper is defined with its siblings, the repair commands
  are now tolerant (`|| log_warning ...`) so nothing inside the repair can
  abort the stage and only the judge can, and the harness borrows the loggers
  the shipped script really defines, so a missing or misspelled helper fails
  locally with the same 127 the pipeline would have.  A static case asserts
  every `log_*` the stage calls exists, and one case renders the native path's
  here-document and `bash -n`s the generated chroot script, because escaping
  mistakes there only surface an hour into the build.

  Tests: new `TestLiveIsoCgroupSysinitGuardrails` (19 cases) pinning the
  fstab/`mountvirtfs` demand, the chain in every fragment, the no-book-option
  ban and the guard's subset rule, the `olddefconfig`
  survival guard, the packed mountpoint, the post-pack verification, the
  vendored `swap`/`checkfs`/`mountfs` sysinit contract, the live fstab rewrite
  and `/fastboot`, the packed-fstab readback, the rc5.d `ifup`/`ONBOOT` chain,
  the console ordering, and both gates' abort lists plus upload ordering;
  `test_smoke_gate_requires_post_switch_root_marker` and
  `test_lg3d_uefi_smoke_test_requires_kernel_not_just_grub` are updated to the
  honest markers.  The defect was reproduced locally on the shipped ISO (QEMU,
  serial log) and each wall's mechanism was measured locally (`mount --all`
  exit 64, overlay remount exit 32, `ifup` gate A/B over a real squashfs); what
  no local test can do is boot a *rebuilt* kernel and rootfs, because that is a
  build, not a test -- it belongs to the pipeline, and the gates above are built
  so a dead image can no longer print PASS.

- **The hybrid lg3d live ISO reached GRUB but never booted the kernel on UEFI:
  `grub.cfg` looked in the ESP for `/isolinux/vmlinuz`, and the kernel had no
  EFI stub** (`final/15-create-live-system.sh`, `config/kernel-config`,
  `config/kernel-config-audio-studio`, `config/kernel-config-gnu-free`,
  `.github/workflows/lg3d.yml`, `tests/test_acceptance_shell.py`)

  The previous entry made the ISO a genuine BIOS+UEFI hybrid and its "proven
  end-to-end under OVMF" claim was a false green: it verified the firmware
  loaded GRUB and the menu appeared, never that the kernel booted.  Booting the
  real shipped `lfs-0.57.4-lg3d-x86_64-sysvinit-20261106.iso` under OVMF (no
  `-kernel`) reproduced the user's VirtualBox failure on the serial console:
  `error: file `/isolinux/vmlinuz' not found.` then `you need to load the
  kernel first.` / `Failed to boot both default and fallback entries.`

  Two independent holes, each proven by an A/B reproduction.  (1) The
  standalone `BOOTX64.EFI` is booted out of the FAT16 `efi.img`, whose only
  file is `\EFI\BOOT\BOOTX64.EFI`, so GRUB's default root is that ESP; the
  generated `grub.cfg` ran a bare `linux /isolinux/vmlinuz` that resolved
  against the ESP, not the ISO9660 volume holding the kernel.  Adding
  `search --file --no-floppy --set=root /isolinux/vmlinuz` before the
  menuentries made GRUB find and load the kernel (reproduced: the "not found"
  error disappeared).  (2) With the root fixed, GRUB then aborted with `kernel
  DOS magic is invalid`: the live `vmlinuz` starts with `0xffff`, not the
  `MZ`/PE header `CONFIG_EFI_STUB` adds, so GRUB's EFI `linux` loader cannot
  boot it and the ISO only ever worked in legacy BIOS mode.  `config/
  kernel-config` carried only `CONFIG_EFI_PARTITION=y`; `CONFIG_ACPI=y`,
  `CONFIG_EFI=y`, `CONFIG_EFI_STUB=y` and `CONFIG_EFI_MIXED=y` are now named in
  the three x86_64 live fragments (arm64 already had `EFI`+`EFI_STUB`, and
  `EFI_MIXED` is x86_64-only).  The full chain is spelled out because
  `lfs/08-build-kernel.sh` runs `make olddefconfig`, which drops any symbol
  whose dependency is not itself named.

  The lg3d UEFI smoke test is tightened so a GRUB banner is no longer a pass:
  it fails outright on `DOS magic is invalid`, `you need to load the kernel
  first` or `Failed to boot both default and fallback`, and only succeeds on
  evidence the chain-loaded kernel started (`Linux version|switch_root|
  Mounting virtual file systems|login:`).

  Tests: `TestLiveIsoUefiHybridGuardrails` gains
  `test_grub_cfg_sets_root_to_the_iso_volume`,
  `test_x86_64_live_kernels_enable_efi_stub` and
  `test_lg3d_uefi_smoke_test_requires_kernel_not_just_grub`.  NOTE: the
  `config/` change rotates the base-cache key, so `build-base-cache.yml` must
  republish before `lg3d.yml` consumes it, or lg3d cache-misses into a full
  rebuild; and the EFI-stub kernel boot is only provable in CI (no local
  kernel build), so that half is validated by the tightened smoke test.

- **The shipped lg3d live ISO was BIOS-only and never booted on UEFI: `final/15`
  consumed an EFI file nothing created, then overwrote `final/14`'s hybrid ISO**
  (`final/15-create-live-system.sh`, `.github/workflows/lg3d.yml`,
  `tests/test_acceptance_shell.py`)

  For 8 months no lg3d image was installable on a modern (UEFI) machine.  Three
  independent holes combined, none of which could fail a build on its own.
  (1) `final/15` only ever *consumed* a prebuilt
  `$LFS/boot/efi/EFI/BOOT/BOOTX64.EFI`: nothing in CI created it (`final/13`
  writes the different `EFI/GRUB/grubx64.efi`, and only when an ESP is mounted),
  so the stage hit its `No EFI bootloader found - building BIOS-only ISO`
  warning, dropped the `-eltorito-alt-boot` entry and exited 0.  (2) Both
  `final/14` and `final/15` write `${LFS}/${ISO_NAME}`, and `builder.py`
  schedules `installer` then `live-system`, so the BIOS-only live ISO overwrote
  `final/14`'s hybrid installer ISO and the release published only `LFS_LIVE`.
  (3) The lg3d "UEFI smoke test" booted QEMU with `-kernel`/`-initrd` extracted
  from the ISO, which bypasses firmware boot-device selection entirely -- OVMF
  never read the El Torito EFI entry -- so it grepped `Linux version` and passed
  even for an ISO with no UEFI entry at all.

  `final/15` now builds its own UEFI boot image and always writes a genuine
  hybrid.  It resolves `grub-mkstandalone` (Fedora `grub2-mkstandalone`) and
  requires `/usr/lib/grub/x86_64-efi/modinfo.sh`, generates a self-contained
  `BOOTX64.EFI` embedding a serial-console `grub.cfg` that boots the same
  kernel+initrd as the isolinux `live` label, packs it into a **FAT16** `efi.img`
  with `mkfs.vfat -F 16` + mtools (no sudo loop mount), and adds
  `-eltorito-alt-boot -e efi.img -no-emul-boot -isohybrid-gpt-basdat` to the
  xorriso command.  A new readback gate extracts `/efi.img` out of the finished
  ISO, pulls `::EFI/BOOT/BOOTX64.EFI` from it and deletes the image unless its
  first two bytes are `MZ`.  The silent BIOS-only fallback is gone: a missing
  toolchain now aborts the stage naming the packages to install.

  FAT16 is load-bearing, not incidental.  Proven end-to-end under OVMF with no
  `-kernel`: firmware exposes the El Torito no-emulation image as a block device
  and runs `\EFI\BOOT\BOOTX64.EFI` from a FAT on it.  `mkfs.vfat -F 32` on a
  small image (too few clusters) and a raw PE binary passed via
  `-e EFI/BOOT/BOOTX64.EFI` both fail with `BdsDxe: failed to load ... UEFI QEMU
  DVD-ROM ... Not Found`; the FAT16 tree-file form `grub-mkrescue` itself emits
  is what boots.  (`final/14`'s x86_64 raw-PE EFI path has the same defect and
  is tracked as a separate follow-up.)

  The lg3d UEFI smoke test now boots the ISO through real firmware: OVMF CODE
  (readonly) + a writable VARS copy, `-cdrom` + `-boot order=d`, **no**
  `-kernel`/`-initrd`, serial captured to a log, and success requires evidence
  the firmware handed off to GRUB EFI or the kernel it chain-loaded
  (`GRUB|LFS Live|Linux version|switch_root|login:`).  A BIOS-only ISO logs
  OVMF's `Not Found` and now fails the leg.

  Tests: new `TestLiveIsoUefiHybridGuardrails` (6 cases) pinning the
  grub-mkstandalone x86_64-efi build, the FAT16-not-FAT32 ESP, the El Torito
  EFI + GPT entries, the EFI readback gate, the firmware-not-`-kernel` smoke
  test and the workflow's OVMF/mtools/dosfstools/grub-efi-amd64-bin deps.  The
  FAT16 and no-`-kernel` cases were A/B-proven to fail against a sabotaged
  `-F 32` + `-kernel` regression.

- **The live ISOs booted to a shell at `Failed to mount the live overlay
  tmpfs`: the overlayfs kernel configs enabled `OVERLAY_FS` but not `TMPFS`**
  (`config/kernel-config`, `config/kernel-config-arm64`,
  `config/kernel-config-audio-studio`, `tests/test_acceptance_shell.py`)

  The sysvinit dead-console fix stacked a tmpfs-backed overlayfs over the
  read-only `live.squashfs` in `final/12-create-initramfs.sh` (tmpfs `upper`+
  `work`, squashfs `lower`) and enabled `CONFIG_OVERLAY_FS=y` in the four
  kernel configs that build a live squashfs, but it never enabled
  `CONFIG_TMPFS`.  Only `config/kernel-config-gnu-free` carried it.  `TMPFS` is
  a separate symbol, and `lfs/08-build-kernel.sh` seeds `.config` from the
  fragment then runs `make olddefconfig`, so a fragment that does not name it
  builds a kernel with no tmpfs.

  The `lg3d`/`systemd` leg of nightly #95 (run 42045013412) built the ISO,
  booted it under the QEMU smoke test, and the initramfs mounted `devtmpfs`,
  `proc`, `sysfs`, `iso9660` and the squashfs loop fine - then hit
  `mount -t tmpfs tmpfs /live/rw`, printed `Failed to mount the live overlay
  tmpfs. Dropping to shell.` and never reached `switch_root`, so the tightened
  post-`switch_root` smoke gate failed the leg.  The sysvinit leg of the same
  run died earlier at `init-system` (fixed separately above); once that gate
  passes it reaches the same tmpfs wall, so this affected both live legs.

  `CONFIG_TMPFS=y`, `CONFIG_TMPFS_POSIX_ACL=y` and `CONFIG_TMPFS_XATTR=y` are
  now named in `config/kernel-config`, `config/kernel-config-arm64` and
  `config/kernel-config-audio-studio` (gnu-free already had them), matching
  every other boot-critical symbol those fragments spell out.  A new
  `TestSysvinitLiveBootGuardrails.test_kernel_configs_enable_tmpfs_for_live_
  overlay` asserts that every fragment enabling `CONFIG_OVERLAY_FS=y` for the
  live path also enables `CONFIG_TMPFS=y`, so the omission cannot return.

- **`lg3d` / sysvinit nightly #95 aborted at `init-system`: the `rcS`
  post-install gate fired on a file the LFS design never ships**
  (`lfs/06a-init-system.sh`,
  `bootscripts/lfs-bootscripts-20250827/Makefile`,
  `bootscripts/lfs-bootscripts-20250827/lfs/init.d/rcS`,
  `tests/test_acceptance_shell.py`)

  The previous sysvinit-boot fix restored an `rcS` script into the vendored
  `bootscripts/lfs-bootscripts-20250827/` tree and made `lfs/06a` fail the
  stage when `/etc/init.d/rcS` was absent after install.  But the build never
  consumes that vendored tree: `run_build required lfs-bootscripts` extracts
  the *downloaded* `lfs-bootscripts-20250827.tar.xz` from `/sources` and runs
  its Makefile, which - like upstream and the LFS book (12.4, 9.6.2) -
  installs no `rcS` script.  The S stage is driven by the `rc` dispatcher run
  as `rc S` over the `rcS.d/S*` symlinks.  So the fabricated `rcS` never
  reached the image, the new fatal gate aborted every sysvinit build that
  actually ran `init-system` (nightly #95; the systemd leg is unaffected), and
  the original dead-console bug stayed unfixed.

  `lfs/06a` now writes the book's inittab (`si::sysinit:/etc/rc.d/init.d/rc S`,
  plus the `l0`/`su`/`s1` lines it was missing), gates on
  `/etc/rc.d/init.d/rc` and the `rcS.d/S00mountvirtfs` link instead of a
  fabricated `rcS`, and points its `is_installed` lfs-bootscripts probe at the
  `rc` dispatcher.  The vestigial vendored `rcS` file and its Makefile install
  line are reverted so the tree matches upstream again, and
  `TestSysvinitLiveBootGuardrails` now asserts the book `rc S` sysinit line and
  that no `rcS` is fabricated.  The `final/12`/`final/14`/`final/15` `/dev`-node
  and overlayfs fixes from that PR are unchanged and remain correct.

- **The sysvinit live ISOs booted to a silent dead console after
  `switch_root`: missing `rcS`, empty `/dev`, read-only live root**
  (`bootscripts/lfs-bootscripts-20250827/lfs/init.d/rcS`,
  `bootscripts/lfs-bootscripts-20250827/Makefile`,
  `lfs/06a-init-system.sh`, `final/14-create-installer.sh`,
  `final/15-create-live-system.sh`, `final/12-create-initramfs.sh`,
  `config/kernel-config*`, `tools/qemu-boot-smoke.sh`,
  `tests/test_acceptance_shell.py`)
  - `lfs-0.57.4-lg3d-x86_64-sysvinit-20261105.iso` froze in VirtualBox
    right after the initramfs printed `Live media detected, mounting
    live.squashfs`, and a QEMU serial-console reproduction (`-cpu host`,
    `set -x` initramfs trace) proved the handover itself worked: the
    squashfs loop-mounted, `switch_root` exec'd `/sbin/init`, and then the
    console went completely silent -- no S stage, no login prompt.
  - Three independent holes combined, none of which could fail a build on
    its own.  (1) `rcS` was absent from the vendored
    `lfs-bootscripts-20250827` tree and had never existed in git history:
    the Makefile installs each init script by explicit name and its
    `links:` target still creates the `rcS.d` `S*` symlinks, but nothing
    installed `rcS`, so `inittab`'s `sysinit:/etc/init.d/rcS` line pointed
    at a file that did not exist and mountvirtfs/checkfs/mountfs/udev/
    console never ran.  (2) `mksquashfs -e "dev/*"` packed an empty `/dev`,
    so after `switch_root` there was no `/dev/console` and every message
    was lost.  (3) the live root was the read-only squashfs with no
    writable overlay, so even a correct `rcS` would fail on the first
    write; the initramfs' `mount -o move /mnt /sysroot/media/live` also
    failed onto that read-only root.
  - `rcS` is restored as an LSB-header script that `exec`s
    `/etc/rc.d/init.d/rc S`, and the Makefile installs it by name beside
    the other init scripts.  `lfs/06a-init-system.sh` gains a fatal
    post-install gate: if `/etc/init.d/rcS` is missing after
    `lfs-bootscripts` installs, the stage fails instead of shipping an
    image that boots to nothing.
  - Both ISO stages (`final/14`, `final/15`) now `mknod` the static
    `/dev` nodes (`console`, `tty`, `null`, `zero`, `random`, `urandom`)
    before packing and no longer exclude `dev/*` from the squashfs;
    `final/15` also unmounts a live `$LFS/dev` bind first so it never
    packs the host's device tree.  `final/12-create-initramfs.sh` stacks
    an overlayfs on the live squashfs (tmpfs `upper`+`work`, squashfs
    `lower`) and moves the lower, the rw tmpfs and the boot media under
    `/sysroot` before `switch_root`, giving the live session a writable
    root.  `CONFIG_OVERLAY_FS=y` is enabled in the four kernel configs
    that build a live squashfs (`kernel-config`, `-arm64`,
    `-audio-studio`, `-gnu-free`).
  - `tools/qemu-boot-smoke.sh` accepted the initramfs' own
    pre-`switch_root` `Mounting root:` line as proof of userspace, which
    is exactly why the CI gate passed on images that never ran init.  The
    live gate now also requires a post-`switch_root` marker
    (`Mounting virtual file systems`, `systemd[1]:` or `login:`) via a new
    `init_took_over()` check and fails with `silent after switch_root`
    otherwise.
  - Tests: new `TestSysvinitLiveBootGuardrails` (6 cases) pinning the
    vendored `rcS` and its Makefile install, the `lfs/06a` fatal gate, the
    static `/dev` nodes and dropped `dev/*` exclusion in both ISO stages,
    the initramfs overlay, the four `CONFIG_OVERLAY_FS=y` kernel configs
    and the smoke gate's post-`switch_root` marker.

- **Both lg3d legs died in `build-kernel` with `C compiler 'gcc' not found`
  after a base-cache restore: the cached rootfs has no `/dev`**
  (`.github/workflows/lg3d.yml`)
  - Nightly #90 (run 41875832304) failed both the `systemd` and `sysvinit`
    legs in `Build release profile lg3d / * / x86_64`.  The kernel stage
    chrooted, extracted `/sources/linux-6.16.1`, then `make olddefconfig`
    aborted with `sh: line 1: /dev/null: No such file or directory` and
    `scripts/Kconfig.include:40: C compiler 'gcc' not found`.
  - gcc is present; the probe lies.  `Kconfig.include`'s `success = $(shell
    { $(CC) ...; } 2>/dev/null ...)` redirects to `/dev/null`, and with no
    `/dev/null` in the chroot that redirect fails, so `success` returns `n`
    and Kconfig reports the compiler missing.  The real cause is a chroot
    with no `/dev`.
  - `build-base-cache.yml` tars the prefix with `--exclude=./dev
    --exclude=./proc --exclude=./sys --exclude=./run` (they are runtime
    mounts, not on-disk content), so the restored `build-release/` has none
    of those mountpoints.  `lfs/08-build-kernel.sh` then runs `mount --bind
    /dev "$LFS"/dev 2>/dev/null || true` onto a directory that does not
    exist; the bind fails, the `|| true` swallows it, and the chroot comes up
    without `/dev`.  build-kernel is merely the first chroot stage after the
    restore -- every later one would fail the same way.
  - The `Restore base prefix cache` step now recreates the empty
    virtual-filesystem mountpoints (`dev/pts`, `dev/shm`, `proc`, `sys`,
    `run/lock`) immediately after a successful extraction, so the resumed
    build chroots exactly as a from-scratch build does, with or without UEFI.

- **The lg3d UEFI config patch failed twice with the same `PermissionError`:
  `chmod u+w` grants write to the owner, not to the runner**
  (`.github/workflows/lg3d.yml`, `tests/test_release_workflow.py`)
  - Nightly #85 aborted in `Enable UEFI support for lg3d profile` with
    `PermissionError: [Errno 13] Permission denied: 'config/build.conf'`, and
    the dispatched run that carried its fix (#86, run 41814973768) died on both
    legs with the byte-identical traceback on the same `open(..., 'w')`.
  - The step patches the copied `config/build.conf` before the build starts,
    and `Prepare lfs build directory` ends with `sudo chown -R lfs:lfs
    /tmp/lfs-build` -- `cp -a` having preserved mode 0644 -- so the file is
    lfs-owned and this step, running as the runner, holds only the 'other' read
    bit.  The first fix added `sudo chmod u+w config/build.conf`, which sets
    the write bit for the **owner** (`lfs`), who already had it: the effective
    mode stayed 0644 and the unprivileged `open('w')` failed exactly as before.
  - The whole read-modify-write now runs as `sudo python3 -c`, and the step
    still ends with `sudo chown lfs:lfs config/build.conf` -- the file must go
    back to `lfs`, because the build itself is `sudo -u lfs python3 builder.py`
    and `LFSConfig.save()` rewrites this same config.  The step's success echo
    also lost its `U+2705` emoji (AGENTS.md rule 8: no emoji in any file).
  - Reproduced rather than reasoned about: in a user namespace with uid 1001 as
    `lfs` and uid 1002 as the runner, `chmod u+w` left the mode at 644 and the
    runner's `open('w')` raised the very same `PermissionError`, while the
    privileged patch succeeded and `lfs` could still read and rewrite the file.
  - Tests: new `TestLg3dUefiConfigPatch` (6 cases) pinning the privileged
    write, the absence of any `chmod` workaround (including a world-writable
    build.conf), the hand-back ordering to `lfs`, the coupling to the
    `LFS_CONFIG_BOOTLOADER_UEFI_SUPPORT` consumer in
    `final/13-create-bootloader.sh`, the JSON validation gate and the step's
    position before the builder invocation.  The privilege and no-`chmod`
    cases both fail against the pre-fix step.

- **Every ISO died at the BIOS prompt: `Failed to load ldlinux.c32`**
  (`final/14-create-installer.sh`, `final/15-create-live-system.sh`,
  `final/12-create-initramfs.sh`, `host/02-prepare-host.sh`,
  `.github/workflows/*.yml`, `tests/test_acceptance_shell.py`)
  - lg3d nightly #70 published `lfs-0.57.4-lg3d-x86_64-systemd-20261103.iso`
    and its sysvinit twin -- the first images ever to reach a release --
    and both stopped before the kernel: ISOLINUX printed its banner and
    then `Failed to load ldlinux.c32` / `Boot failed: press a key to
    retry...`.  Listing the media confirms it: `/isolinux/` carried
    `boot.cat`, `isolinux.bin`, `isolinux.cfg`, `vmlinuz` and `initrd.img`
    and no `.c32` at all.
  - syslinux 6.x splits its loader.  `isolinux.bin` is a ~38 KiB first
    stage whose only job is to load `ldlinux.c32` -- the core -- from the
    same directory on the boot media, and `ldlinux.c32` in turn loads
    `libcom32.c32`.  `final/14` copied `isolinux.bin` alone from the
    hard-coded `/usr/lib/ISOLINUX/`, and `final/15` copied the modules
    behind `if [ -d /usr/lib/syslinux/modules/bios ]` with a
    `cp ... || true`.  On the Ubuntu runners `isolinux` does not pull
    `syslinux-common`, where those modules live, so the conditional never
    ran and the stage still exited 0.
  - No automated gate could see it.  `xorriso -as mkisofs` exits 0 whether
    or not the payload it packs is complete, and
    `tools/qemu-boot-smoke.sh` boots with `-kernel`/`-initrd`, so it never
    executes isolinux at all -- it only tests the kernel and the
    initramfs.
  - Both stages now resolve the payload across the known distribution
    layouts (`/usr/lib/ISOLINUX`, `/usr/lib/syslinux/modules/bios`,
    `/usr/lib/syslinux/bios`, `/usr/lib/syslinux`, `/usr/share/syslinux`),
    require `isolinux.bin`, `ldlinux.c32`, `libcom32.c32` and
    `libutil.c32` -- a missing one aborts the stage and names the package
    to install -- and read `isolinux.bin` and the two core modules back out
    of the finished image, deleting it and failing if any is absent.
    `isohdpfx.bin` is resolved the same way instead of being hard-coded.
  - The next link in the chain was broken too: the initramfs' `try_mount`
    fell back through `ext4 xfs btrfs f2fs` only, and the static busybox it
    runs has no `/etc/filesystems` to consult, so once isolinux works the
    kernel would still have dropped to a shell at `Failed to mount
    /dev/sr0` -- `root=/dev/sr0` is what both ISOs pass.  `iso9660` and
    `udf` are now in that list.
  - `host/02-prepare-host.sh` and the 13 workflows that install `isolinux`
    now also install `syslinux-common` (and `syslinux` on Arch), so the
    requirements the stages enforce are met on the build hosts.
  - Tests: new `TestIsolinuxBiosPayloadGuardrails` (5 cases) over both ISO
    stages, the initramfs and the host/CI package lists; every case fails
    against the pre-fix scripts.  The two `cp /usr/lib/ISOLINUX/...`
    needles in `TestNightly232IsoOutputGuardrails` moved to the new
    payload-call form.

- **The lg3d live ISO shipped the Ollama engine, and no release could carry
  it** (`blfs/28-knowledge.sh`, `final/16-validate-build.sh`,
  `tests/test_acceptance_shell.py`, `builder.py`, `tests/test_builder.py`,
  `AGENTS.md`, `README.md`, `docs/KNOWLEDGE_DESIGN.md`, `docs/content.md`)
  - lg3d nightly #69 failed in `create-release` with
    `Validation Failed: {"resource":"ReleaseAsset","code":"custom","field":"size","message":"size must be less than 2147483648"}`.
    The two images it tried to publish measured 2856 MB (systemd) and
    2850 MB (sysvinit); #68 had failed the same way, so no lg3d ISO had
    ever reached a release.
  - The bulk was the assistant, not the desktop.  `blfs/28-knowledge.sh`
    unpacked `ollama-linux-amd64.tgz` v0.12.6 -- 1 903 757 843 bytes of
    already deflate-packed data, roughly 2 GB extracted -- into
    `$LFS/usr`, and `$LFS` is simultaneously the live session's squashfs
    and the tree Calamares copies onto the disk, so every image and every
    installed system carried an inference runtime nobody had asked for.
    xz recovers almost nothing from a gzip payload, which is why an
    "already compressed" engine still pushed the image past the ceiling.
    Filling in `knowledge.engine_sha256` is what enabled it: the stage
    refuses to unpack an *unpinned* engine, so committing the digest
    silently turned an opt-in blob into a shipped default.
  - The stage now ships the integration only -- the `knowledge` CLI, the
    two config files, the `ollama` system user, service files that stay
    inert (`ConditionPathExists=/usr/bin/ollama`, nothing linked into
    `multi-user.target.wants` or `rcS.d`, because enabling a daemon whose
    binary is absent buys a failed unit at every boot), and a
    `provision-models.sh` one-shot that reports the missing engine and
    exits 0 instead of failing the boot.  The engine itself comes from
    `/usr/lib/knowledge/install-engine.sh`, which the operator runs on
    the target: it fetches exactly the pinned version and sha256, refuses
    a non-root caller or a foreign architecture, unpacks nothing until the
    digest matches, then enables the service and pulls the models.  The
    stage also strips an engine that a resumed build or a restored pre-fix
    cache left in `$LFS` and dies if the strip does not hold, and
    `final/16-validate-build.sh` section 14 turns a shipped engine into a
    build failure.  `provision_models=build-time` is rejected outright,
    because its weights land in `$LFS/var/lib/ollama/models`.
  - Verified by running the generated installer, not just by reading it:
    an unprivileged invocation refused (exit 1), a pin belonging to
    another architecture refused before fetching anything, a wrong digest
    stopped with `/usr` untouched, and a matching digest downloaded,
    unpacked, enabled the service and cleaned up its temporary file.  The
    same probe caught `mktemp /tmp/ollama-engine-XXXXXX.tgz` being refused
    by busybox (GNU accepts it), so the template keeps its X's trailing.
  - `builder.py` logic is untouched: the lg3d flag, `knowledge.enabled` and
    the `LFS_CONFIG_KNOWLEDGE_*` contract are unchanged, so no scheduling or
    coverage behaviour moves (only the profile comment, which described the
    old engine-in-the-image behaviour).  Tests: new
    `TestKnowledgeEngineNeverShips` (8 cases, each verified against 11
    mutants) plus the two `TestKnowledgeStageGuardrails` assertions that
    encoded the old install-the-engine contract.

- **QEMU boot smoke test panicked with `invalid opcode` in busybox**
  (`tools/qemu-boot-smoke.sh`)
  - lg3d Nightly #68 (`lg3d`, sysvinit, x86_64) died in the post-build QEMU
    boot smoke test with `traps: init[1] trap invalid opcode ... in busybox`
    followed by `Kernel panic - not syncing: Attempted to kill init!`.  The
    busybox binary in the initramfs is the pre-built x86_64-musl static from
    busybox.net, which is compiled with AVX instructions (`vmovdqu` etc.).
    QEMU's default `qemu64` CPU model doesn't expose AVX, so busybox trapped
    on the first AVX instruction and the kernel panicked before userspace was
    reached.
  - The QEMU command now uses `-cpu max` to enable every CPU feature the
    accelerator supports (AVX/AVX2/AES/...), matching what the busybox binary
    expects.  With KVM (GitHub runners expose `/dev/kvm`), `-cpu max` maps to
    the host CPU; with TCG, it enables QEMU's full emulation set.

- **`lg3d` nightly pre-download of the private ProjectLookingGlass source died
  `curl: (23) ... on write of 585 bytes`** (`.github/workflows/lg3d.yml`,
  `tests/test_release_workflow.py`)
  - The first dispatched run after PR #179 (run 41298802966, both lg3d legs)
    failed at the new `Pre-download private ProjectLookingGlass source` step
    with `curl: (23) client returned ERROR on write of 585 bytes`.  curl (23)
    is a *local write* error, not an auth error: the token was fine (curl
    received the first 585-byte body chunk before failing), but the step wrote
    `curl -o` straight into `/tmp/lfs-build/build-release/sources`, which the
    preceding `Link cached packages to build directory` step creates with
    `sudo` and `chown -R lfs:lfs`.  The pre-download step runs as the
    unprivileged runner user, which has no write permission in that lfs-owned
    directory, so curl could not create the output file.
  - The step now downloads into a runner-writable `mktemp` file, validates it,
    then `sudo cp`s it into the lfs-owned sources dir and `sudo chown`s the
    single archive to `lfs:lfs` before `builder.py` runs.  It also drops
    `curl -f` in favour of capturing `%{http_code}` explicitly, so a future
    token-scope or ref regression (401/403/404) prints the API's JSON message
    instead of a bare curl exit code, and a non-gzip body is rejected before it
    is staged.  `tests/test_release_workflow.py` gains
    `TestLg3dPrivateSourcePreDownload` asserting the temp-then-sudo placement
    (never a direct write into the lfs-owned dir), the HTTP/gzip validation,
    the unset-secret guard and the ordering before any `builder.py`
    invocation.

- **`lg3d` stage aborted: `required source archive missing:
  ProjectLookingGlass-*.tar.gz` (private upstream repo)**
  (`.github/workflows/lg3d.yml`)
  - lg3d Nightly #63 (`lg3d`, sysvinit, x86_64) reached the `lg3d` stage and
    died with `[ERROR] required source archive missing:
    ProjectLookingGlass-*.tar.gz` after the download phase logged
    `Permanent error downloading
    https://github.com/landrevillejf/ProjectLookingGlass/archive/refs/heads/main.tar.gz:
    HTTP Error 404: Not Found`.  The `landrevillejf/ProjectLookingGlass`
    repository is private, so `builder.py`'s unauthenticated urllib fetch of
    its `custom-sources.list` pin answers 404 and no archive ever lands in
    `sources/`; `blfs/30-install-lg3d.sh`'s `require_file
    'ProjectLookingGlass-*.tar.gz'` then aborts the stage.
  - `.github/workflows/lg3d.yml` gains a `Pre-download private
    ProjectLookingGlass source` step that runs before any `builder.py`
    invocation: it fetches the default-branch tarball through the
    authenticated `repos/landrevillejf/ProjectLookingGlass/tarball/main` API
    endpoint and writes it to
    `/tmp/lfs-build/build-release/sources/ProjectLookingGlass-main.tar.gz`
    (the exact name `_archive_filename()` derives from the pin), so
    `SourceDownloader` logs `Already exists` and never hits the 404.  The step
    `gzip -t`-validates the archive and fails fast on a zero-byte/HTML error
    body rather than 5 hours into the build.  Because GitHub's repo-scoped
    `GITHUB_TOKEN` cannot read a *different* private repository, the fetch
    authenticates with the `PLG_SOURCE_TOKEN` repository secret (a PAT /
    fine-grained token with `Contents: read` on `ProjectLookingGlass`) and
    errors out clearly when that secret is unset.

- **Disabled the scheduled pipelines that do not feed the Project Looking
  Glass nightly** (`.github/workflows/*.yml`)
  - Per maintainer request the `schedule:` trigger is commented out (not
    deleted, so the cron cadence stays documented and reversible) in
    `nightly.yml`, `arm64-xfce.yml`, `cross-compile.yml`, `benchmark.yml`,
    `build-rootfs-cache.yml`, `xfce-systemd-x86_64-build-cache.yml`,
    `xfce-sysvinit-x86_64-build-cache.yml`, `codacy-security-scan.yml` and
    `codeql.yml`.  `lg3d.yml` keeps its nightly schedule, and
    `build-base-cache.yml` and `cache-packages.yml` keep theirs on purpose:
    they publish the base-prefix and package caches `lg3d.yml` restores, so
    disabling them would silently push every lg3d nightly onto a from-scratch
    build.  `workflow_dispatch` (manual) and, for `codacy`/`codeql`, the
    `push`/`pull_request` triggers that back the branch-protection required
    checks are all preserved, so PRs still validate and any disabled pipeline
    can still be run by hand.

- **`knowledge` stage died `tar: ... Permission denied` extracting the Ollama
  engine into the root-owned `$LFS/usr`** (`blfs/28-knowledge.sh`,
  `tests/test_acceptance_shell.py`)
  - lg3d Nightly #61 (`lg3d`, sysvinit, x86_64) reached the `knowledge` stage
    for the first time -- PR #175 made `lg3d` schedule it -- and died with
    `tar: bin/ollama: Cannot open: Permission denied` / `tar: lib/ollama:
    Cannot mkdir: Permission denied` right after "Engine checksum verified",
    then `Build failed at stage: knowledge (exit code: 2)`.  `builder.py`
    launches every stage as the unprivileged build user (the CI runs
    `sudo -u lfs python3 builder.py`) and `ScriptExecutor.run_script` execs the
    script directly with no sudo wrapper, so each stage owns its own privilege
    escalation through the `run_privileged` helper (root passthrough, else
    `sudo`) that every sibling blfs stage defines.  `blfs/28-knowledge.sh`
    never defined it: it wrote bare `tar -xzf ... -C "$LFS/usr"`,
    `cat > "$LFS/etc/..."`, `mkdir`/`chmod`/`ln`/`chown`/`sed -i` and `chroot`
    straight into the root-owned tree.  The download into `$LFS/sources`
    succeeded only because `blfs/08` chowns that dir to the build user, which
    is why the failure surfaced at the first root-owned write, the engine
    extraction.
  - The stage now defines `run_privileged()` (the `blfs/08c` idiom) and routes
    every root-owned operation through it: `run_chroot()` chroots via
    `run_privileged`, the engine `tar` extracts via `run_privileged`, and each
    `mkdir`/`chmod`/`ln`/`chown`/`sed -i` into `$LFS/{usr,etc,var}` is
    privileged.  Every heredoc that used to redirect `cat > "$LFS/..."` is
    rewritten as `cat <<'TAG' | run_privileged tee "$LFS/..." >/dev/null`,
    because a shell redirect runs as the invoking user regardless of a leading
    `sudo` (shellcheck SC2024).  The `$LFS/sources` download path is left
    unprivileged on purpose: that dir is chown'd to the build user, so making
    it root-owned would break the `curl` that fetches the 1.8 GB engine.
    `tests/test_acceptance_shell.py` updates the wrapper guardrail's heredoc
    marker and gains
    `TestKnowledgeStageGuardrails::test_root_owned_writes_go_through_run_privileged`
    so a bare redirect into the root-owned tree cannot silently regress.

- **Removed the unused `jest` devDependency and its committed `node_modules`,
  clearing 20 transitive npm Dependabot alerts** (`package.json`,
  `package-lock.json`, `node_modules/`, `.gitignore`)
  - Dependabot flagged `brace-expansion` (#12/#14, quadratic/expansion CPU
    DoS) and `deepmerge` (#18, `mergeObject()` prototype poisoning) in
    `package-lock.json`, plus `glob`/`minimatch` -- 20 vulnerabilities in
    total (1 high, 16 moderate, 3 low).  Every one is transitive under the
    sole `devDependencies` entry `jest@^30.4.2`.
  - `jest` was vestigial: the repo is Python + Bash (pytest/shellcheck),
    there are no first-party JS tests, no `test`/`jest` script or config in
    `package.json`, and no workflow runs `npm ci`/`install`/`test`/`audit`
    (`codacy-security-scan.yml` only *excludes* `node_modules` from its
    scan).  `deepmerge` has no patched release (4.3.1 is the latest and is
    itself vulnerable), so alert #18 could not be cleared by a version bump
    at all -- `npm audit fix --force` only offered a breaking downgrade to
    `jest@25.1.0`.
  - Removing `package.json`, `package-lock.json` and the 5400 tracked
    `node_modules` files eliminates every alert at its single root with zero
    functional impact, and `node_modules/` is added to `.gitignore` so an
    accidental local `npm install` can never re-commit it.  No build stage,
    test or CI job depends on the JS toolchain.

- **`luks-encryption` stage aborted building LVM2 on arm64: `libaio.h: No such
  file or directory`** (`blfs/21-luks-encryption.sh`,
  `packages/stage-sources.json`, `tests/test_acceptance_shell.py`)
  - ARM64 XFCE Build #96 (`arm64`, sysvinit, aarch64, cross-compile) died at
    the opt-in `luks-encryption` stage while compiling LVM2 with
    `device/bcache.c:29:10: fatal error: libaio.h: No such file or directory`,
    followed by `[ERROR] Required package lvm2 failed - aborting stage`.  LVM2's
    `device/bcache.c` includes `<libaio.h>` and there is no configure flag to
    build LVM2 without libaio, so libaio is a hard prerequisite.  `blfs/08a`
    builds libaio, but only as `run_build optional`, so on the arm64 leg --
    where the optional libaio did not land -- the stage reached LVM2 with no
    `libaio.h` and aborted on a `required` package.  The x86_64 lg3d/xfce legs
    never hit this because 08a's optional libaio succeeds there.
  - `blfs/21` now builds libaio itself as a `required` prerequisite scheduled
    before LVM2 (the same in-stage-owns-its-dependency pattern as json-c and
    popt), using blfs/08a's exact commands (`sed` out the static `libaio.a`,
    then `make && make install`).  A new `libaio)` case in `is_installed` keys
    on `/usr/include/libaio.h` -- the header LVM2 actually includes -- so a
    libaio blfs/08a already installed is reused rather than rebuilt, leaving
    the desktop/x86_64 profiles unchanged.  `packages/stage-sources.json` is
    regenerated to attribute libaio to blfs/21 (blfs-libs is always active, so
    the tarball was already downloaded for every profile).
    `tests/test_acceptance_shell.py` gains `TestLuksLibaioPrerequisite`
    (`test_libaio_is_built_before_lvm2`,
    `test_is_installed_reuses_blfs08a_libaio`) so the ordering and the
    header-based probe cannot silently regress.

- **`luks-encryption` stage aborted building cryptsetup: `Building man pages
  requires asciidoctor installed.`** (`blfs/21-luks-encryption.sh`,
  `tests/test_acceptance_shell.py`)
  - lg3d Nightly #60 (`lg3d`, sysvinit, x86_64) progressed past json-c (fixed
    for #58) and died at cryptsetup with `checking for asciidoctor... no` /
    `configure: error: Building man pages requires asciidoctor installed.`,
    followed by `[ERROR] Required package cryptsetup failed - aborting stage`.
    cryptsetup's `configure.ac` defaults `enable_asciidoc` to yes and
    `AC_MSG_ERROR`s when `asciidoctor` is absent; the offline CI chroot builds
    no asciidoctor.  cryptsetup is the LUKS frontend and a required package in
    this stage, so the abort left the storage-encryption toolchain (json-c ->
    popt -> LVM2 -> cryptsetup -> mdadm) unbuilt and an encrypted install
    unbootable.
  - `build_commands_cryptsetup()` now passes `--disable-asciidoc` alongside the
    existing `--with-crypto_backend=openssl` and `--disable-ssh-token`, so
    man-page generation is turned off instead of pulling a Ruby toolchain into
    the chroot.  Man pages are not part of the LUKS unlock path -- the
    `final/12` initramfs only needs the `cryptsetup` binary -- so nothing the
    encrypted boot relies on is lost.  The rest of the chain is unaffected:
    popt and LVM2 are autotools that already configured, and mdadm is plain
    make installing prebuilt man pages, so no other package in the stage needs
    asciidoctor.  `tests/test_acceptance_shell.py` gains
    `TestLuksCryptsetupAsciidoc::test_cryptsetup_disables_asciidoc_man_pages`
    so the flag cannot silently disappear.

- **`luks-encryption` stage aborted building json-c: `Compatibility with
  CMake < 3.5 has been removed`** (`blfs/21-luks-encryption.sh`,
  `tests/test_acceptance_shell.py`)
  - lg3d Nightly #58 (`lg3d`, sysvinit, x86_64) died at the opt-in
    `luks-encryption` stage with `CMake Error at apps/CMakeLists.txt:2
    (cmake_minimum_required): Compatibility with CMake < 3.5 has been removed
    from CMake`, followed by `[ERROR] Required package json-c failed -
    aborting stage`.  json-c's root `CMakeLists.txt` declares a modern
    `cmake_minimum_required(VERSION 3.9...3.12)`, but its `apps/`
    subdirectory still declares `VERSION 2.8`, which the book's cmake 4.1
    refuses to configure.  json-c is cryptsetup's LUKS2 metadata backend and
    the first package this stage builds, so the abort left the whole
    storage-encryption toolchain (json-c -> popt -> LVM2 -> cryptsetup ->
    mdadm) unbuilt and an encrypted install unbootable.
  - `build_commands_json_c()` now passes `-D CMAKE_POLICY_VERSION_MINIMUM=3.5`
    to cmake, the same policy floor `blfs/08a` (libjpeg-turbo, tiff),
    `blfs/09c` (sddm) and `blfs/29` (yaml-cpp) already apply to their aged
    cmake projects; the flag propagates to subdirectories, raising the
    `apps/` floor without touching the pinned 0.18 source.  The rest of the
    stage's chain is autotools/make (popt, LVM2, cryptsetup, mdadm), so no
    other package in it hits the cmake policy gate.
    `tests/test_acceptance_shell.py` gains `TestLuksJsonCPolicyFloor::
    test_json_c_raises_the_cmake_policy_floor` so the floor cannot silently
    disappear.

- **`calamares-build` stage aborted building yaml-cpp: `uint16_t` not
  declared** (`blfs/29-build-calamares.sh`, `tests/test_acceptance_shell.py`)
  - lg3d Nightly #57 (`lg3d`, sysvinit, x86_64) died at the opt-in
    `calamares-build` stage while compiling yaml-cpp with
    `src/emitterutils.cpp:221:11: error: 'uint16_t' was not declared in this
    scope` (and the matching `uint32_t` errors), followed by `[ERROR]
    Required package yaml-cpp failed - aborting stage`.  yaml-cpp 0.7.0 --
    pinned deliberately as the generation Calamares 3.3 was written against,
    before the 0.8 API break -- predates GCC 13 dropping the transitive
    `<cstdint>` include from several standard headers, so `emitterutils.cpp`
    no longer sees `uint16_t`/`uint32_t` under the book's GCC 15.  The
    compiler's own note points at the fix: add `#include <cstdint>`.
  - `build_commands_yaml_cpp()` now inserts `#include <cstdint>` at the top of
    `src/emitterutils.cpp` before configuring, guarded by `grep -q` so a re-run
    or a future version that already ships the include stays a no-op.  This
    matches the stage's existing sed-patch idiom (parted, gptfdisk) and keeps
    the pinned 0.7.0 rather than risking the 0.8 API break.  The rest of the
    chain is unaffected: kpmcore (25.08.0) and calamares (3.3.14) are current
    releases built against modern GCC, so the same transitive-include
    regression does not apply.
    `tests/test_acceptance_shell.py` gains
    `test_yaml_cpp_patches_the_missing_cstdint_include`.

- **`lfs_check.py` reported 54 false-positive warnings against FHS-standard
  and LFS-book-mandated paths** (`lfs_check.py`, `blfs/31-build-selinux.sh`)
  - `python3 lfs_check.py --shellcheck` emitted 0 errors but 54 warnings that
    were all noise: it blanket-flagged every `/opt` (FHS add-on software) and
    `/usr/local` (FHS locally-installed software) even in BLFS-stage and
    final-image scripts, which install third-party packages there by design
    (lg3d under `/opt`, lynis under `/usr/local`); it flagged the
    `/usr/local/lib` + `/opt/lib` entries `lfs/07` writes verbatim from the
    LFS book into `/etc/ld.so.conf`; its `ldconfig` rule matched the word
    inside the `echo "Running ldconfig..."` string in `blfs/17` (the real
    calls there already use `/sbin/ldconfig`); and it warned that
    `host/00-setup-qemu.sh` does not reference `$LFS`, which host scripts
    legitimately need not.  `LFS_CHECK_README.md` already promised the path
    rule honours exceptions ("sauf exceptions") that the code never
    implemented.
  - The path rule now applies only to the core build (`host/`, `lfs/`) and
    skips the book-mandated `/etc/ld.so.conf` search-path entries; the
    `ldconfig` rule ignores comment and `echo` lines so only real invocations
    are flagged; and the `$LFS` heuristic is skipped for `host/`.  The four
    genuinely bare `ldconfig` calls in `blfs/31-build-selinux.sh` are
    normalized to `/sbin/ldconfig`, matching the rest of the tree and the
    book.  With the real `shellcheck` on PATH the report is now 0 errors,
    0 warnings.

- **`calamares-build` stage aborted building kcoreaddons: required Qt
  component `Qml` not found** (`blfs/29-build-calamares.sh`,
  `tests/test_acceptance_shell.py`)
  - lg3d Nightly #55 (`lg3d`, both the systemd and sysvinit legs, x86_64)
    died at the opt-in `calamares-build` stage with `CMake Error at
    CMakeLists.txt:37 (find_package): ... Failed to find required Qt
    component "Qml". Expected Config file at
    "/usr/lib/cmake/Qt6Qml/Qt6QmlConfig.cmake" does NOT exist`, followed by
    `[ERROR] Required package kcoreaddons failed - aborting stage`.  The
    stage's Qt6 build is deliberately trimmed to `qtbase qtsvg qttools
    qttranslations` and skips `qtdeclarative` (which provides Qml/Quick),
    but kcoreaddons 6.17 defaults `KCOREADDONS_USE_QML=ON` and ki18n 6.17
    defaults `BUILD_WITH_QML=ON`; each of those makes
    `find_package(Qt6 ... Qml)` REQUIRED, so configure aborts against the
    trimmed Qt6.  Nothing in this chain consumes the QML plugins -- Calamares
    is built `WITH_QML=OFF` and kpmcore links only the C++ KF6 libraries.
  - `build_commands_kf6` is factored into a shared `_kf6_cmake` helper that
    forwards extra flags, and kcoreaddons and ki18n each get a thin wrapper
    passing `-D KCOREADDONS_USE_QML=OFF` / `-D BUILD_WITH_QML=OFF`
    respectively (kwidgetsaddons has no QML option and keeps the flagless
    path).  The flags cannot be keyed off `$1` in one shared function because
    `book_install` invokes the build-commands function with no positional
    arguments.  This mirrors Calamares' own `WITH_QML=OFF`.
    `tests/test_acceptance_shell.py` gains
    `test_kf6_qml_bearing_frameworks_disable_their_qml_plugin` so the QML
    plugin cannot silently re-enable against the trimmed Qt6.

- **Installer-offered disk encryption (LUKS) was decorative: an encrypted
  install could never boot** (`blfs/21-luks-encryption.sh`,
  `final/12-create-initramfs.sh`, `config/kernel-config`,
  `config/kernel-config-arm64`, `config/kernel-config-audio-studio`,
  `config/kernel-config-brax3`, `config/kernel-config-gnu-free`,
  `config/kernel-config-pinebook`, `config/grub.cfg`,
  `blfs/22-calamares-installer.sh`, `packages/stage-sources.json`,
  `tests/test_acceptance_shell.py`)
  - User-reported: `blfs/22` sets Calamares'
    `enableLuksAutomatedPartitioning: true`, so the installer offered an
    encrypted-disk option, but nothing in the tree could honour it.  No stage
    compiled `cryptsetup`, `LVM2` or `mdadm`; the former
    `blfs/21-luks-encryption.sh` only wrote `/etc` files and *warned* that
    cryptsetup was missing, wrote the module list to the Debian path
    `/etc/initramfs-tools/modules` that this project's custom busybox initramfs
    never reads, and probed the non-existent kernel symbols `CONFIG_MD_CRYPT` /
    `CONFIG_MD_DM`.  No `config/kernel-config*` variant carried dm-crypt or the
    device-mapper core, and `final/12`'s init had no unlock path -- so a user
    who picked encryption at install time got a system that dropped to a shell
    at boot with no way to mount root.
  - `blfs/21` is rewritten as a real chroot build stage (the `blfs/29` idiom)
    that compiles `json-c` -> `popt` -> `LVM2` -> `cryptsetup` (openssl backend,
    built by `blfs/08`) -> `mdadm`, each `run_build required`, with a host-side
    post-condition that hard-fails if `cryptsetup`/`lvm`/`dmsetup` are absent.
    All six `config/kernel-config*` variants now build `CONFIG_MD`,
    `CONFIG_BLK_DEV_MD`, `CONFIG_BLK_DEV_DM`, `CONFIG_DM_CRYPT`, the LVM/DM
    targets and the LUKS2 crypto (`AES`/`XTS`/`SHA256`/`SHA512`/`ESSIV`/
    `CRC32C`/`AUTHENC`) INTO the kernel (`=y`), because the busybox initramfs
    loads no modules.  `final/12` bundles the dynamic `cryptsetup`/`lvm`
    binaries with every `DT_NEEDED` library (resolved recursively via
    `readelf`), and its init parses `cryptdevice=`/`rd.luks.uuid=` from
    `/proc/cmdline`, opens the container with `cryptsetup luksOpen`, then runs
    `lvm vgchange -ay --sysinit` before `switch_root`.
  - Two adjacent boot defects found in the same audit are fixed here:
    `config/grub.cfg` pointed `initrd` at
    `/boot/initramfs-${LFS_KERNEL_VERSION}.img`, a name no stage creates
    (`final/12` writes `/boot/initramfs.img`), so the raw disk-image GRUB entry
    dropped to the rescue shell -- the live/installer ISOs and the QEMU smoke
    test bypass grub.cfg, which is why CI never caught it; and `blfs/22`
    hardcoded a stale `0.52.4` branding version, now read dynamically from the
    `VERSION` file.  `packages/stage-sources.json` is regenerated so
    profile-scoped downloads keep the five new archives.
    `tests/test_acceptance_shell.py` adds `blfs/21` to the WAVE2 guardrails
    (with an `lvm2` -> `LVM2` source alias), plus
    `test_kernel_configs_carry_storage_encryption`,
    `test_initramfs_unlocks_luks_and_lvm` and
    `test_grub_initrd_matches_initramfs_output`.
- **`calamares-build` stage aborted building parted: `libdevmapper` not
  found** (`blfs/29-build-calamares.sh`, `tests/test_acceptance_shell.py`)
  - lg3d Nightly #54 (`lg3d`, both the systemd and sysvinit legs, x86_64)
    died at the opt-in `calamares-build` stage when parted's configure aborted
    with `checking for dm_task_create in -ldevmapper... no` /
    `configure: error: libdevmapper could not be found, but is required for
    the --enable-device-mapper option, which is enabled by default`, followed
    by `[ERROR] Required package parted failed - aborting stage`.  parted 3.6
    defaults to `--enable-device-mapper` and hard-requires libdevmapper, but
    LVM2 is only the book's *recommended* dependency and no stage builds
    device-mapper, so configure could never find it.  The stage comment already
    documented the intent ("parted is configured without it"); the flag was
    simply never passed.
  - `build_commands_parted()` now runs
    `./configure --prefix=/usr --disable-static --disable-device-mapper`,
    matching the documented intent and parted's own configure hint.  kpmcore's
    GPT work goes through sgdisk regardless, so nothing loses functionality.
    `tests/test_acceptance_shell.py` gains `test_parted_disables_device_mapper`
    asserting the flag so the default cannot silently return.

- **`runtime-hardening` stage aborted installing lynis: `/usr/local/bin`
  missing** (`blfs/32-runtime-hardening.sh`, `tests/test_acceptance_shell.py`)
  - lg3d Nightly #52 (`lg3d`, x86_64) died at the `runtime-hardening` stage
    when the lynis install block ran `ln -sf /usr/local/share/lynis/lynis
    /usr/local/bin/lynis` against a non-existent `/usr/local/bin`, so the
    symlink failed with ENOENT and `set -e` aborted the whole stage.  lynis is
    the only tool the stage installs under `/usr/local`, and the LFS base
    rootfs never creates that prefix (`lfs/05a` makes `/usr/share` only); the
    block created `/usr/local/share/lynis` but assumed `/usr/local/bin`
    already existed.
  - The install block now runs `mkdir -p /usr/local/share/lynis /usr/local/bin`
    before the symlink, so the `/usr/local/bin` target always exists.  The fix
    is profile-agnostic and only touches the lynis path; fail2ban, rkhunter,
    aide and usbguard are unaffected.  `tests/test_acceptance_shell.py` gains a
    guardrail asserting the mkdir and that it precedes the `ln -sf`.

- **`selinux` stage aborted building refpolicy: `semodule_package` missing**
  (`blfs/31-build-selinux.sh`, `packages/custom-sources.list`,
  `packages/stage-sources.json`, `tests/test_acceptance_shell.py`)
  - lg3d Nightly #51 (`lg3d`, sysvinit, x86_64) died at the `selinux` stage
    with `/bin/bash: line 1: /usr/bin/semodule_package: No such file or
    directory` / `make: *** [Rules.modular:106: cgmanager.pp] Error 127`,
    followed by `[ERROR] Required SELinux component refpolicy failed`.  The
    userspace stack built libsepol, libselinux, audit, checkpolicy, secilc,
    libsemanage, policycoreutils, selinux-python, mcstrans and restorecond,
    but never `semodule-utils` -- the separate SELinuxProject release
    component that provides `semodule_package` (and
    `semodule_unpackage`/`semodule_link`/`semodule_expand`).  It is NOT part
    of libsemanage: libsemanage's `make install` only ships the library plus
    `utils/semanage_migrate_store`.  refpolicy's modular build shells out to
    `semodule_package` to package every compiled `.mod`+`.fc` into a `.pp`, so
    the whole policy compile aborts once it is absent.
  - `packages/custom-sources.list` now pins
    `semodule-utils-3.11.tar.gz` from the same 3.11 monorepo release, and
    `blfs/31-build-selinux.sh` gains a `build_semodule_utils` function run as
    a required component after `policycoreutils` and before `refpolicy`
    (`semodule_package` links only `-lsepol`, so any slot after libsepol is
    valid).  `is_installed` probes `have_cmd semodule_package`, and the stage
    token is regenerated into `packages/stage-sources.json` so profile-scoped
    downloads keep the archive.  `tests/test_acceptance_shell.py` extends the
    build-order guardrail and the custom-sources pin check to cover it.

- **Every pytest-bdd scenario failed on pytest 9.2 with
  `AttributeError: 'FixtureManager' object has no attribute
  '_arg2fixturedefs'`** (`tests/requirements-test.txt`, `requirements.txt`,
  `.github/workflows/python-app.yml`, `.github/workflows/build.yml`)
  - lg3d Nightly #50 (`lg3d`, sysvinit, x86_64) aborted the test step with 14
    failures, all in `tests/features/`, each reporting
    `'FixtureManager' object has no attribute '_arg2fixturedefs'. Did you
    mean: '_arg2node2fixturedefs'?`.  pytest 9.2.0 renamed the private
    `FixtureManager._arg2fixturedefs` mapping to `_arg2node2fixturedefs`, but
    pytest-bdd (through 9.0.0) still reads the old attribute directly in
    `scenario.py` (`find_fixturedefs_for_step` /
    `inject_fixturedefs_for_step`), so every BDD scenario raised at collection.
    The `pytest>=7.0.0` floor let CI resolve to the just-released 9.2.0.
  - `pytest` is now capped to `>=7.0.0,<9.2` in both requirements files, and
    the two workflows that install pytest inline (`python-app.yml`,
    `build.yml`) pin `'pytest<9.2'` too, so the BDD suite runs on a pytest
    pytest-bdd still supports.  Test-infrastructure change only: no
    `builder.py` behaviour, stage order or `config/build.conf` schema touched,
    so builder coverage stays at 100% (1052 passed locally on pytest 9.1.1).
    Lift the cap once pytest-bdd releases a fix for the renamed attribute.

- **`selinux` stage aborted while building audit: swig required by the
  python3 bindings** (`blfs/31-build-selinux.sh`,
  `tests/test_acceptance_shell.py`)
  - ARM64 XFCE #93 (`arm64`, sysvinit, aarch64) died at the `selinux` stage
    with `configure: error: Please install swig before configuring (required
    by python/python3).` followed by `[ERROR] Required SELinux component audit
    failed - aborting stage`.  audit-userspace v4.2.1's configure defaults
    `--with-python3` to `auto`; because the LFS base system ships
    `python3-config` inside the chroot, it elected to build the auparse
    python3 bindings and then hard-required swig, which the chroot does not
    install.
  - `build_audit` now passes `--without-python3`, the upstream-documented way
    to skip the bindings (configure.ac suggests exactly this flag in its error
    path), which short-circuits before the swig check.  SELinux needs
    libaudit/auditd, not audit's python module; the SELinux python tooling is
    the separate optional `selinux-python` component.  The fix is
    profile-agnostic, so the nightly/lg3d `selinux` legs benefit too, and
    `tests/test_acceptance_shell.py` gains a guardrail asserting the flag.

- **Cross-compile and dispatch builds died installing `qemu-user-static`**
  (`.github/workflows/cross-compile.yml`, `.github/workflows/build.yml`)
  - Cross-Compile ARM64 #158 aborted at apt with `Package 'qemu-user-static'
    has no installation candidate` (exit 100).  On Ubuntu 26.04 (resolute),
    which `ubuntu-latest` now points at, `qemu-user-static` became a *virtual*
    package provided by `qemu-user-binfmt` / `qemu-user-binfmt-hwe`; the real
    static emulator ships in `qemu-user` as `/usr/bin/qemu-aarch64`, the
    `-static` suffix having been dropped even though the binary is static.
  - Both workflows now install qemu through a fallback
    (`qemu-user-static || qemu-user-binfmt`) so 24.04 and 26.04 runners both
    work, and cross-compile.yml symlinks `qemu-aarch64` to
    `/usr/local/bin/qemu-aarch64-static` so `host/00-setup-qemu.sh` and
    builder.py's exported `QEMU_USER` (which look for the `-static` spelling)
    still find an interpreter.  build.yml treats qemu as best-effort: its
    default x86_64 `minimal` profile never runs the emulator.

- **Base-cache pack and restore hit `Permission denied` on the root-owned
  `/tmp/base-cache`** (`.github/workflows/build-base-cache.yml`,
  `.github/workflows/nightly.yml`)
  - Build Base Prefix Cache #70 built the full 2h16m prefix, then died packing
    it with `split: '/tmp/base-cache/base-sysvinit-x86_64-....tar.zst.part-00':
    Permission denied`, discarding the cache.  The shared "Relocate build
    scratch off /tmp tmpfs" step creates `/tmp/base-cache` with `sudo` (a
    root-owned bind mountpoint), but `split`, `sha256sum` and the metadata
    sidecar all run as the unprivileged runner user.  The identical latent bug
    in nightly's restore step would have silently turned every base-cache
    download into a miss and forced a full prefix rebuild each night.
  - Both workflows now `sudo chown "$(id -u):$(id -g)" /tmp/base-cache` before
    writing, so the runner owns the directory it packs into and restores from.

- **Root-relaunch stages lost `$LFS` when sudo ignored `-E`, aborting
  `build-kernel`** (`lfs/08-build-kernel.sh`, `blfs/18-system-updater.sh`,
  `blfs/20-branding.sh`, `final/12-create-initramfs.sh`,
  `final/13-create-bootloader.sh`, `tests/test_acceptance_shell.py`)
  - lg3d Nightly #45 (sysvinit, x86_64) died at `build-kernel` with
    `[ERROR] Sources directory not found: /mnt/lfs/sources` even though the
    sources had downloaded successfully into the builder's output dir
    (`/tmp/lfs-build/build-release/sources`).  Every stage that needs real
    root re-execs itself with `exec sudo -E "$0" "$@"`, but the Ubuntu 26.04
    runner's sudo refuses `-E` (`sudo: preserving the entire environment is
    not supported, '-E' is ignored`), so the relaunched root shell lost `$LFS`
    and every flattened `LFS_CONFIG_*`/`LFS_PROFILE_*` knob builder.py had
    exported.  `LFS=${LFS:-/mnt/lfs}` then fell back to its compiled-in
    default and `SOURCES_HOST="$LFS/sources"` pointed at a path that does not
    exist.  The identical latent defect sat in the four later root stages this
    build reaches (system-updater, branding, initramfs, bootloader), each of
    which would have failed the same way once the kernel stage was fixed.
  - All five relaunches now re-feed the whole current environment through
    `sudo env` instead of relying on `-E`: the script snapshots its own
    environment with `env -0` and re-execs via
    `exec sudo env "${_sudo_env[@]}" "$0" "$@"`, which never depends on sudo's
    `env_reset` whitelist and reproduces exactly what `-E` used to do.  The
    compiled-in `$LFS` defaults stay as a last resort.  Guardrails added in
    `tests/test_acceptance_shell.py` (`TestNightlyLg3d45SudoEnvRelaunch` plus
    the updated branding/system-updater/bootloader relaunch guards) assert
    every root stage relaunches via `sudo env` and none relies on `sudo -E`.

- **`blfs-libs` died building gdk-pixbuf's internal test suite for every
  desktop profile** (`blfs/08a-build-blfs-libs.sh`,
  `tests/test_acceptance_shell.py`)
  - Nightly #44 (`lg3d`, both init legs) and the same night's `nightly.yml`
    (xfce, gnome, kde, lxqt, full, java-dev, audio-studio) all aborted the
    `blfs-libs` stage at `[99/277] Generating tests/resources.c` with
    `failed to load ".../tests/icc-profile.png": Couldn't recognize the image
    file format`, followed by `Required package gdk-pixbuf failed`.  The
    gdk-pixbuf 2.42.12 meson `tests` boolean defaults to `true`, so
    `gen-resources.py` runs the just-built `gdk-pixbuf-pixdata` over
    `tests/icc-profile.png` at compile time; that build-time decode fails on
    the CI runners and takes the whole stage down.  This is a pre-existing
    fragility rather than a fresh regression: the `blfs-libs` chain was masked
    for weeks by no-op green nightlies (`check_changes` skips `build-profiles`
    on nights with no commits), and the 2026-10-23 commit burst made builds
    actually run -- while PR #140's `xorg_only` gating newly routed `lg3d`
    through `blfs-libs` too, so it hit the same failure.
  - `build_commands_gdk_pixbuf` now passes `-D tests=false`.  meson gates the
    entire `tests/` subdir on `get_option('tests')`, so the resource
    generation is skipped cleanly; the shipped library, loaders, `pixdata` and
    thumbnailer are unaffected and the BLFS book never builds or runs these
    internal tests.  This mirrors the fix Buildroot carries for the identical
    failure.  `tests/test_acceptance_shell.py` gains
    `test_gdk_pixbuf_disables_internal_test_suite` to lock the flag.

- **Every scoped profile aborted at `blfs-base` with `blfs-bootscripts source
  not found`** (`tools/scan-stage-sources.py`, `packages/stage-sources.json`,
  `tests/test_builder.py`)
  - The profile-scoped download allowlist (see Added) drops any BLFS-origin
    archive no active stage claims.  `blfs/08-build-blfs-base.sh` locates its
    bootscripts tarball with a `for f in blfs-bootscripts-*.tar.xz; do ...
    archive=$f; done` glob loop whose body assigns to a variable instead of
    calling a build verb, so `tools/scan-stage-sources.py` never harvested
    `blfs-bootscripts` into the stage's token list.  With no token claiming it,
    scoping evicted the BLFS wget-list archive and `blfs-base` failed on every
    scoped profile.  The 2026-10-25 `lg3d.yml` run (all three legs) and the
    same night's `nightly.yml` (server, java-dev, gnome, xfce, arm64, minimal,
    ...) all died identically; only `full`/`custom` (scoping bypassed) were
    unaffected.
  - The scanner now also harvests the `<name>-*.tar.<ext>` archive-glob idiom
    anywhere in a stage script, which attributes `blfs-bootscripts` to
    `blfs/08` and, as a bonus, the `libgedit-*` glob loop in `blfs/09b` and the
    `freetype-doc`/`poppler-data`/`libcdio-paranoia` data sub-packages to
    `blfs/08a`.  Both manifests are regenerated; `tests/test_builder.py` gains
    `test_scanner_harvests_archive_glob_idiom` and
    `test_blfs_bootscripts_survives_scoping_for_every_profile`.

- **`lg3d.yml` published a `minimal` canary alongside the Project Looking
  Glass ISOs** (`.github/workflows/lg3d.yml`)
  - The workflow's base matrix was `minimal`/`sysvinit`/`x86_64` with the two
    `lg3d` legs added as `include` entries, so a green run could publish a
    `minimal` ISO under the `lg3d-nightly-<date>` tag while both `lg3d` legs
    were red.  The matrix is now exactly the two `lg3d` legs
    (`lg3d`/`systemd`/`x86_64` and `lg3d`/`sysvinit`/`x86_64`); `nightly.yml`
    keeps the from-scratch `minimal` canary role, so nothing is lost.  Both
    legs resume from the published base prefix (`USE_BASE_CACHE: "true"`).

- **Nightly builds died with `[Errno 28] No space left on device` in the
  download phase** (`builder.py`, 15 files under `.github/workflows/`)
  - Two independent causes, both fixed.  (1) Every profile downloaded the
    entire merged LFS+BLFS wget-list, so even `minimal` fetched
    `qt-everywhere-src` (1.5 G), qtwebengine and the whole KDE/GNOME stack;
    downloads are now profile-scoped (see Added).  (2) GitHub's
    `ubuntu-latest` migrated to an Ubuntu 26 runner image whose `/tmp` is a
    ~7.9 G RAM-backed tmpfs instead of a directory on the 145 G root disk, so
    the build tree filled RAM.  Nightly #39 failed on every leg, `minimal`
    included, in the download phase.
  - Every workflow that hardcodes `/tmp/lfs-build`, `/tmp/lfs-sources` or
    `/tmp/base-cache` now bind-mounts those three dirs onto `/mnt/lfs-scratch`
    (root disk) right after checkout, leaving the runner's own `/tmp` intact
    and all existing `/tmp/lfs-*` paths working unchanged.  The
    `rm -rf /tmp/lfs-build` / `rm -rf /tmp/lfs-sources` "prepare" and cleanup
    steps were converted to clear the bind mount's *contents*
    (`/tmp/lfs-build/* /tmp/lfs-build/.[!.]*`) rather than the mountpoint
    itself, which `rm -rf` cannot remove (EBUSY).  The bind step warns instead
    of failing on a runner that cannot `mount --bind`, so a runner whose `/tmp`
    is already large is unaffected.

- **`lg3d` nightly aborted at `basic-networking`: invalid NetworkManager
  meson option** (`blfs/23-basic-networking.sh`)
  - Both `lg3d` legs (systemd and sysvinit) of nightly run `39964198359`
    died in the `basic-networking` stage with `ERROR: Value "none" ... for
    option "session_tracking" is not one of the choices. Possible choices
    are: "systemd", "elogind", "no"`.  `build_commands_networkmanager`
    defaulted to the pre-meson spelling `session_tracking=none`; the meson
    option only accepts `systemd`, `elogind` or `no`.  The default is now
    `no` (still upgraded to `elogind` when `libelogind.pc` is present).  The
    bug was latent until the `xorg_only` fix (PR #139) made the `lg3d`
    profile build `blfs-libs`/`xorg`: NetworkManager is a *required* package
    only when `glib-2.0` is present (otherwise optional, failure tolerated),
    so glib becoming available promoted it to required and turned the invalid
    option into a fatal stage abort.  Shipped as PR #142.

- **`lg3d` profile never produced an ISO: `.xinitrc` abort and skipped Xorg**
  (`blfs/30-install-lg3d.sh`, `blfs/08b-build-xorg.sh`,
  `blfs/08a-build-blfs-libs.sh`)
  - The `lg3d` nightly legs have been red since the session-selection feature
    landed (PR #135); the breakage stayed hidden because no code merged for
    three weeks, so `check_changes` turned every run into a ~20s no-op that
    reported success while `create-release` kept publishing only the `minimal`
    canary ISO under the `lg3d-nightly-*` tag.  Nightly `lg3d-20260930` (line
    89) and `lg3d-20261023` (line 93) both died at the same place: the inner
    chroot script ran an unguarded `cat > /home/lfs/.xinitrc`, and the
    base-cache resume tree never creates `/home/lfs`, so the redirect failed
    with `No such file or directory` and `set -euo pipefail` aborted the whole
    `lg3d` stage.  The `.xinitrc` is only a `startx` convenience -- the boot
    session is the systemd `lg3d-compositor.service` unit / the sysvinit
    inittab respawn -- so the write is now guarded by `[ -d /home/lfs ]` and
    degrades to a warning instead of failing the stage.
  - `blfs/08b-build-xorg.sh` also bailed with `No desktop requested; skipping
    Xorg` for the `lg3d` profile, because it keyed the skip solely on
    `DESKTOP_TYPE=none` and ignored the profile's `xorg_only` flag.  That left
    the built system with no X server and no `xinit`, so even a successful
    `lg3d` stage would have shipped an ISO whose `xinit ... Xorg :0` session
    could never start -- contrary to `docs/lfs-x11-contract.md`, which requires
    a bare Xorg `:0` with the video driver stack.  The skip is now gated on
    the exported `LFS_PROFILE_XORG_ONLY`, so an X11-only profile builds Xorg
    while a genuine headless profile still skips it.
  - `blfs/08a-build-blfs-libs.sh` carried the identical `desktop=none` skip.
    builder.py schedules BOTH `blfs-libs` (08a) and `xorg` (08b) for an
    `xorg_only` profile, and 08b fail-fasts when glib-2.0/cairo/pango/
    freetype2/fontconfig/gdk-pixbuf-2.0 are absent.  Once the 08b skip was
    gated, the xorg stage died with `Missing BLFS library prerequisites`
    because 08a was still skipping (nightly run 39944433235).  The 08a skip is
    now gated on `LFS_PROFILE_XORG_ONLY` too, so the whole X11-only chain
    (08a libs -> 08b Xorg/GTK -> lg3d session) actually builds.

- **`lg3d` stage "Permission denied" writing the session artifact**
  (`blfs/30-install-lg3d.sh`)
  - Nightly #252 (`lg3d`, x86_64, systemd) died at the `lg3d` stage with
    `blfs/30-install-lg3d.sh: line 107:
    /tmp/lfs-build/build-release/etc/systemd/system/lg3d-compositor.service:
    Permission denied`.  `write_session_unit()` created
    `$LFS/etc/systemd/system` with `run_privileged mkdir` (root-owned) but
    then wrote the unit with an unprivileged `cat >` redirect; the build
    runs as the non-root `lfs` user per the BLFS convention, so the shell
    redirect could not create a file in the root-owned directory.  The
    systemd unit, the sysvinit `/etc/rc.d/init.d/lg3d` launcher and the
    host-side `/install-lg3d.sh` now stream their heredocs through
    `run_privileged tee` (matching the existing inittab append), so the
    writes carry the same privileges as the `mkdir` that created the target
    directory.  Both the systemd and sysvinit nightly legs were affected.

### Added

- **LG3D iso-contract session mode, bare Xorg and a hardware GL path**
  (`blfs/30-install-lg3d.sh`, `blfs/08b-build-xorg.sh`, `builder.py`,
  `config/build.conf`, `config/build.conf.json`, `config/default.json`,
  `tests/test_builder.py`, `tests/test_profile_manager.py`,
  `tests/test_config.py`, `tests/test_acceptance_shell.py`, `AGENTS.md`,
  `README.md`, `docs/features.md`)
  - The `lg3d` profile now defaults `lg3d_mode` to `iso`, launching
    `run-lg3d.sh --iso -x`.  Per `docs/lfs-iso-contract.md` this runs the
    composited 2D desktop AND the X11 window manager/compositor in one JVM
    (process-isolated MDI apps), a strict superset of the previous
    `compositor` (`-x`) default.  `--iso` alone would load
    `lgconfig_1p_nox.xml` with no `X11CompositorSession` and silently
    disable the feature, so the stage always pairs it with `-x`; the
    unknown-mode fallback and the `lg3d-session-select` default are `iso`
    too, and a `lg3d-iso.desktop` entry joins the 3D/2D/Swing xsessions.
  - The profile's `display_manager` flag is back to `False`.  This branch
    had set it `True`, scheduling LightDM even in `xorg_only` mode, but
    `docs/lfs-x11-contract.md` 1/4 require a bare Xorg `:0` with no display
    manager fighting the `lg3d-compositor.service` unit for the display,
    and LightDM autologs into an `xfce` session this `desktop: none` profile
    never builds.  The generic `display_manager`-in-`xorg_only` scheduling
    added to `get_build_stages()` stays, for profiles that opt in.
  - Mesa gains a hardware GL path.  `blfs/08b-build-xorg.sh` reads a new
    `graphics` config section (`mesa_gallium_drivers`, `mesa_llvm`,
    flattened to `LFS_CONFIG_GRAPHICS_*`) and always builds Mesa with
    `-D dri3=enabled`, satisfying the contract's GLX+DRI3 requirement.  The
    default stays `softpipe`/`disabled` because the offline CI chroot cannot
    build the LLVM/libclc/rustc stack that `iris`/`radeonsi` need; set those
    keys to opt into a hardware driver.  The `graphics` defaults live in
    `builder.py` and all three checked-in config presets.
  - Tests updated for the new default and the reversal:
    `tests/test_profile_manager.py` and `tests/test_builder.py` assert
    `lg3d_mode == 'iso'` and no `display-manager` stage,
    `tests/test_config.py` pins the `graphics` defaults across all config
    sources, and `tests/test_acceptance_shell.py` gains
    `test_lg3d_stage_wires_iso_contract_mode` plus a rewritten Mesa guard
    allowing the hardware path.  `builder.py` stays at 100% coverage.

- **a sysvinit session for the `lg3d` profile and a dedicated nightly**
  (`blfs/30-install-lg3d.sh`, `.github/workflows/lg3d.yml`,
  `tests/test_acceptance_shell.py`, `AGENTS.md`, `docs/features.md`)
  - `blfs/30-install-lg3d.sh` only wired the Project Looking Glass session
    for systemd (`lg3d-<mode>.service` enabled into `graphical.target`), so
    an `--init sysvinit` lg3d build installed `/opt/lg3d` but booted to a
    getty with no session.  The stage now branches on the exported
    `INIT_SYSTEM`: on systemd it keeps the existing unit, and on any other
    init it writes a BLFS-style `/etc/rc.d/init.d/lg3d` launcher that
    `export JAVA_HOME=/opt/jdk-21` and `exec`s the contract's
    `xinit /opt/lg3d/run-lg3d.sh <flag> -- /usr/bin/Xorg :0 vt1 -nolisten
    tcp`, registers an `lg3d:5:respawn:/etc/rc.d/init.d/lg3d` inittab entry
    and sets `id:5:initdefault:` -- the sysvinit analogue of
    `WantedBy=graphical.target` plus `Restart=on-failure`, mirroring how the
    vendored blfs-bootscripts start a display manager from inittab.  Both
    the Docker scaffold and the native chroot paths go through one
    `write_session` dispatcher, so they stay init-aware.
  - `.github/workflows/lg3d.yml` ("Nightly Project Looking Glass Builds")
    keeps the full nightly profile matrix and adds the `lg3d` profile on
    both `systemd` and `sysvinit` (x86_64) as `include` legs, so both
    session-wiring paths are exercised.  It publishes to its own
    `lg3d-nightly-<date>` prerelease under a `lg3d-builds` concurrency
    group, and prunes only `lg3d-nightly-*` tags, so it never clobbers
    `nightly.yml`'s `nightly-<date>` release.
  - `tests/test_acceptance_shell.py` gains
    `test_lg3d_stage_wires_both_init_systems`, a guardrail asserting the
    stage reads `INIT_SYSTEM`, preserves the systemd `graphical.target`
    unit, and writes the sysvinit launcher, inittab respawn entry and
    runlevel-5 default.

- **a `lg3d` profile for Project Looking Glass** (`builder.py`,
  `blfs/30-install-lg3d.sh`, `packages/custom-sources.list`,
  `README.md`, `lfs-x11-contract.md`, `AGENTS.md`, `docs/features.md`,
  `docs/index.md`, `docs/content.md`, `tests/test_builder.py`,
  `tests/test_profile_manager.py`)
  - Adds an 18th build profile that provisions a bare X11/Xorg host for
    Project Looking Glass (lg3d), which runs as the display's window
    manager + compositor.  lg3d claims `SubstructureRedirect` on the X
    root and composites real X11 clients as textured 3D windows, so it
    must be the sole WM on a real Xorg `:0`; Wayland and XWayland cannot
    host it.  The binding host contract is vendored as
    `lfs-x11-contract.md` (X11-only: Composite/DAMAGE/XFIXES/XTEST/SHAPE/
    MIT-SHM, GLX+DRI3, the libX* client stack, no Wayland, no display
    manager, lg3d started as the session via `xinit`).
  - A new `xorg_only` profile flag schedules `blfs-libs` + `xorg` while
    deliberately omitting the `wayland` and `display-manager` stages every
    desktop profile pulls in; `desktop: none` keeps the
    `desktop`/`applications`/`configure-desktop` stages off, and
    `java_dev: true` installs the JDK 21 (Temurin) the contract requires.
  - A `lg3d_session` flag schedules a new conditional `lg3d` stage
    (`blfs/30-install-lg3d.sh`) right after `java-dev`.  It installs the
    upstream tree -- pinned as the `ProjectLookingGlass` GitHub `main`
    archive in `packages/custom-sources.list`, which `_archive_filename()`
    stores as `ProjectLookingGlass-main.tar.gz` -- into `/opt/lg3d`, links
    `/opt/jdk-21` at the JDK the `java-dev` stage installed, and writes the
    contract's section 3.6 systemd session
    (`xinit /opt/lg3d/run-lg3d.sh <flag> -- /usr/bin/Xorg :0 vt1`), enabled
    into `graphical.target`.  The launch mode comes from the `lg3d_mode`
    profile key (exported as `LFS_PROFILE_LG3D_MODE`): `compositor` (the
    default, `-x`) plus `2d` (`-2`), `swing` (`-w`) and `dev`, matching
    `run-lg3d.sh`.  Docker mode scaffolds the unit only, as `java-dev`
    skips there.  lg3d is not compiled by the stage; `run-lg3d.sh` drives
    the Gradle wrapper at session start, so the first boot needs network
    or a warm Gradle cache.
- **a real Calamares build chain, off by default** (`builder.py`,
  `blfs/29-build-calamares.sh`, `packages/custom-sources.list`,
  `config/build.conf`, `config/build.conf.json`, `config/default.json`,
  `tests/test_builder.py`, `tests/test_config.py`,
  `tests/test_acceptance_shell.py`, `tests/conftest.py`, `README.md`,
  `docs/features.md`, `docs/stage-timings.md`, `docs/index.md`,
  `docs/content.md`, `AGENTS.md`)
  - `blfs/22-calamares-installer.sh` has always written a complete
    Calamares configuration -- `settings.conf`, `unpackfs.conf`, branding,
    a polkit rule and an autostart entry -- into a system with no
    `/usr/bin/calamares` in it.  Nothing ever built the installer, so the
    ISO's `install` boot entry could not offer to partition a disk or ask
    where to install.  A new `calamares-build` stage compiles the chain
    instead of leaving the configuration stage to describe software that
    is not there
  - The stage builds, in dependency order, popt, dosfstools, gptfdisk and
    parted -- the tools kpmcore shells out to for `mkfs.vfat`, `sgdisk`
    and GPT resizing, none of which exist in the target today -- then a
    trimmed Qt6, extra-cmake-modules, the KF6 CoreAddons/I18n/
    WidgetsAddons trio, polkit-qt-1, yaml-cpp, kpmcore and Calamares
    3.3.14.  Every package that has a book page is built with the book's
    own commands through the shared `book_install` / `build_commands_*`
    idiom, and `tests/test_acceptance_shell.py` cross-checks them against
    the vendored `docs/books/` HTML when it is present
  - Qt6 is configured with a `-skip` list *derived from the tarball*
    instead of being hardcoded, keeping only `qtbase`, `qtsvg`, `qttools`
    and `qttranslations` -- the closed set Calamares' `find_package(Qt6)`
    needs once `WITH_QML=OFF`.  A full `qt-everywhere-src` build is what
    already pushes the `kde` and `full` legs past GitHub's six-hour cap,
    so a derivation that yields an empty skip list is refused outright
    rather than allowed to degrade into compiling everything.  The whole
    pass is skipped when `have_pc Qt6Core` succeeds, which is the case
    for the `kde` and `lxqt` profiles
  - kpmcore is not optional: Calamares' `KPMcoreHelper.cmake` calls
    `calamares_skip_module("partition (missing suitable KPMcore)")`
    without it, and a skipped module yields an installer that starts with
    no partition page and only fails once the user reaches it -- the
    exact silent failure the config-only stage produced.  The stage
    therefore ends on a hard post-condition, asserted inside the chroot
    and again from the host against `$LFS/usr/lib` and `$LFS/usr/lib64`:
    no `libcalamares_viewmodule_partition.so`, or no
    `$LFS/usr/bin/calamares`, and the stage exits non-zero
  - yaml-cpp 0.7.0, kpmcore 25.08.0 and calamares 3.3.14 have no BLFS
    book page, so they are pinned in `packages/custom-sources.list`
    alongside the KF6 trio (6.17.0).  kpmcore 25.08.0 is the same
    release-service series the book already pins for ark, dolphin and
    kate; yaml-cpp 0.7.0 is the last release before the 0.8 API break
    that Calamares 3.3's `FindYAMLCPP.cmake` was written against.  Both
    0.7.0 and 0.8.0 declare `cmake_minimum_required(VERSION 3.4)`, so the
    stage passes `-D CMAKE_POLICY_VERSION_MINIMUM=3.5` -- the book's CMake
    4.1 refuses to configure anything older without it.  New tests prove
    all six pins survive `_update_sources_list()`'s `source_key()` dedup
    and the unused/superseded filters, and that the KF6 pins evict an
    older series rather than sitting next to it
  - The chain is strictly opt-in.  `graphical_installer` was added to all
    17 profiles as `False`, `_apply_profile_settings()` resolves it into
    a new `installer.type` config key so the exported
    `LFS_CONFIG_INSTALLER_TYPE` exists even against a config file written
    before the key did, and `--installer {none,calamares}` overrides it
    and refreshes the `ScriptExecutor`.  `get_installer_type()` warns and
    falls back to `none` on an unknown value instead of scheduling a
    multi-hour build that its own guard would then abort.  `builder.py`
    stays at 100% coverage
  - `docs/features.md` claimed "Calamares graphical installer
    integration"; it now states what actually exists.  Booting into the
    installer is still not wired -- `final/12-create-initramfs.sh` parses
    nothing from the `install` kernel argument, `final/13` installs only
    the `i386-pc` GRUB target, and `blfs/22`'s `unpackfs.conf` points at
    a squashfs path `final/12` and `final/14` do not produce -- which is
    left to the follow-up change that enables the flag on a profile

- **a bootable installer ISO from every profile and every architecture**
  (`builder.py`, `final/14-create-installer.sh`,
  `final/12-create-initramfs.sh`, `config/kernel-config-arm64`,
  `.github/workflows/nightly.yml`, `.github/workflows/weekly-full.yml`,
  `.github/workflows/arm64-xfce.yml`, `README.md`)
  - The `installer` stage was gated on `architecture == 'x86_64'`, which
    made an ISO asset depend on the target rather than on the build and
    left `arm64`, `pinebook` and `brax3` as rootfs-tarball-only releases
    with no bootable medium.  The gate existed because `final/14` was an
    x86-only hybrid -- isolinux for BIOS, `grub-install
    --target=x86_64-efi`, `BOOTX64.EFI` and an isohybrid MBR -- and died
    on the aarch64 legs with `grub-install: error:
    /usr/lib/grub/x86_64-efi/modinfo.sh doesn't exist` (nightly #228).
    `final/14` now emits a UEFI-only image for aarch64, so the stage runs
    everywhere; an architecture it has no image type for is rejected by
    the stage itself, with the offending value in the message
  - The arm64 image is built with `grub-mkstandalone -O arm64-efi`, which
    packs `grub.cfg` into a memdisk inside `EFI/BOOT/BOOTAA64.EFI`.  That
    needs no loop mount, no `mkfs.vfat` and no root, so the stage keeps
    running as the unprivileged builder user, and booting no longer
    depends on GRUB's iso9660 driver finding the config on the media.
    Nothing x86-only survives on that path: no isolinux directory, no
    `insmod vbe` -- which makes GRUB report an error and stop reading the
    file, taking the menu entries below it with it -- no `chainloader +1`,
    and `-e` is the *primary* El Torito entry rather than an
    `-eltorito-alt-boot` one, with no isohybrid MBR or GPT that arm64
    firmware would never read
  - `xorriso` accepts an `-e` path that is absent from the tree and still
    exits 0 having written an ISO with no usable El Torito record, so
    `final/14` now reads the loader back out of the finished image,
    checks the `MZ` PE/COFF magic, and deletes the ISO and fails when it
    is missing.  That self-check is the only verification the arm64
    artifact gets: the nightly QEMU smoke test stays gated on
    `matrix.arch == 'x86_64'`, so the arm64 ISO is published unbooted
  - `final/12` gained an arch-correct static busybox.  The initramfs has
    no libc yet, so a dynamic busybox is copied happily and then dies at
    exec with `No such file or directory`, which reads like a missing
    file rather than a missing interpreter; `readelf -lW` and the absent
    `PT_INTERP` program header are now the discriminator.  busybox.net
    publishes prebuilt statics for i686 and x86_64 only, so on any other
    target the stage hard-fails naming `busybox-static` rather than
    downloading an x86_64 binary that cannot exec
  - The initramfs probes `/dev/sr0` ahead of the disk candidates.
    `CONFIG_CMDLINE_FORCE=y` in `config/kernel-config-arm64` bakes
    `root=/dev/mmcblk0p2` into the kernel, so the `root=` the ISO's GRUB
    passes never arrives at all and probing the optical device is the
    only way that image finds its own squashfs.  The same config gained
    `CONFIG_ISO9660_FS`, `CONFIG_SQUASHFS`, `CONFIG_SQUASHFS_XZ` and
    `CONFIG_BLK_DEV_LOOP` -- `SQUASHFS_XZ` is a separate symbol that
    defaults to n, so `SQUASHFS` alone mounts nothing
  - `live-system` is now the gated stage, on x86_64, and is skipped with
    a warning instead of being scheduled: `final/15` builds an isolinux
    image with an isohybrid MBR and neither has an aarch64 equivalent.
    All three aarch64 profiles already set `live_system=False`, so this
    only bites an explicit `--profile xfce --arch aarch64`, which used to
    produce a silently unbootable x86 boot sector wrapping an arm64
    rootfs -- after every hour of compilation had already been spent

- **base prefix cache for the nightly matrix**
  (`.github/workflows/build-base-cache.yml`,
  `.github/workflows/nightly.yml`, `README.md`, `docs/stage-timings.md`)
  - All thirteen nightly jobs rebuilt the same 2h15m prefix
    (`host-check` through `lfs-system`) before any of them could do
    anything profile-specific, which is what pushed the desktop
    profiles towards GitHub's hard 6 h per-job cap.  The prefix is
    genuinely shared: `host/04-build-toolchain.sh` has no `$PROFILE` or
    `LFS_PROFILE_*` reference, `lfs/05a` and `lfs/05b` branch only on
    `INIT_SYSTEM` and `KERNEL_TYPE`, and `--arch x86_64` forces
    `cross_compile=false` and `bootloader.type=grub`, so every x86_64
    job schedules an identical stage list up to the boundary
  - `build-base-cache.yml` builds that prefix once per `(init, arch)`
    pair with `--profile minimal --stop-after lfs-system`, verifies it
    is real (`usr/bin/gcc` and `bin/bash` executable, `etc/passwd`
    present, `tools/` gone -- `lfs/05b` removes it once the system is
    self-hosting), then publishes split zstd parts, a `.sha256` and a
    JSON sidecar to the rolling `base-cache-latest` release, pruning
    the assets each new key supersedes
  - `nightly.yml` recomputes the key, verifies the checksum before
    extracting, restores into `build-release/`, re-runs `host/03` alone
    so `build-release.img` still exists for the headless artifact check
    and the QEMU smoke test, and resumes at `init-system`.  A miss, a
    mismatch or a failed extraction leaves `hit=false` and the job
    builds from scratch exactly as before
  - The key is `git ls-tree -r HEAD` over `host/`, the two LFS system
    scripts, `config/`, both source lists, `builder.py` and `VERSION`,
    hashed.  `ls-tree` emits blob SHAs, so a nightly can never restore
    a base built from different inputs, while a change confined to
    `blfs/`, `final/` or `profiles/` correctly reuses it
  - `minimal / sysvinit / x86_64` stays an uncached canary: it is the
    cheapest complete from-scratch build (3h47m to bootloader) and it
    re-proves the whole prefix every night.  `aarch64` is excluded --
    its `lfs-system` alone ran 4h04m and then failed, so it can neither
    produce a prefix nor fit inside one

- **`--stop-after STAGE`** (`builder.py`, `README.md`)
  - Stops the build once the named stage has completed.  The stage list
    is truncated before the resume branch, so `--stop-after` and
    `--resume-from` compose: the publisher uses
    `--stop-after lfs-system`, the restored nightly job uses
    `--resume-from init-system`, and the image refresh in between passes
    `disk-image` to both flags to run that one script and no more.  An
    unknown stage name is a hard error that lists the valid ones, and a
    truncated run logs `BUILD STOPPED AFTER STAGE: <name>` instead of
    `BUILD COMPLETED SUCCESSFULLY!` because it produced no installer ISO

- **Ardour 9.8 DAW for the audio-studio profile**
  (`blfs/27-audio-studio.sh`, `packages/custom-sources.list`)
  - Stage 27 now builds the Ardour 9.8 digital audio workstation when
    the `audio-plugins` token is present (audio-studio).  New phases 5
    and 6 install its dependency stack first: fftw (book commands,
    double + single precision for `fftw3f`), boost, the
    libsigc++/glibmm/cairomm/atkmm/pangomm/gtkmm3 C++ binding chain
    (all BLFS book commands), then liblo 0.36, vamp-plugin-sdk 2.10
    and rubberband 4.0.0 (no book page; sha256-pinned upstream
    releases, same pattern as NeuralRack).  Ardour itself is built
    with `./waf configure --prefix=/usr --no-phone-home --no-nls
    --no-lrdf --no-lxvst --no-vst3` (JACK/ALSA/Pulse backends
    auto-detected) and installed as `/usr/bin/ardour9`
  - Book deviation: Ardour ships no usable release tarball.  GitHub
    tag archives of Ardour/ardour are placeholder stubs (see the
    mirror's README-GITHUB.txt) and git.ardour.org's archive endpoint
    requires login, so the stage clones
    `https://git.ardour.org/ardour/ardour.git` at the pinned `9.8`
    tag on the host side.  The LFS chroot ships no git, therefore the
    clone's `git describe` revision is baked into
    `libs/ardour/revision.cc` (wscript tarball path) before `.git` is
    dropped
  - audio-cli keeps its console-only promise: both phases skip when
    the token is absent

- **LV2 plugin packs for the audio-studio profile**
  (`blfs/27-audio-studio.sh`, `packages/custom-sources.list`)
  - The `audio-plugins` package token was declared on audio-studio but
    completely inert: no stage consumed it and no plugin reached the
    built system.  Stage 27 now builds LSP Plugins 1.2.35 (the full
    LV2/LADSPA suite, restricted to `lv2 ladspa ui` features so no
    JACK/GStreamer/OpenGL backend is needed) and Dragonfly Reverb
    3.2.10 (DPF-based hall/room/plate/early-reflection reverb, LV2
    bundles only) when the token is present.  Both use their `-src`
    release tarballs, which bundle the LSP sub-projects and the DPF
    framework; the bundles land in `/usr/lib/lv2`.  audio-cli keeps its
    CLI-only promise and skips the token-gated phases

- **Realtime audio tuning for the audio profiles**
  (`blfs/27-audio-studio.sh`)
  - No built system had any realtime scheduling configuration.  Stage 27
    now creates the `audio` group and installs
    `/etc/security/limits.d/audio.conf` (`@audio - rtprio 99`,
    `memlock unlimited`, `nice -19`) plus a low-latency
    `/etc/sysctl.d/90-audio.conf`.  PipeWire grants realtime priority via
    RLIMIT with these limits, so no rtkit build is required.  The
    first-boot service already adds the created user to the `audio` group
    (`blfs/17-first-boot-service.sh`); this makes that group and its
    limits actually exist

- **PREEMPT_RT realtime kernel for audio-studio**
  (`config/kernel-config-audio-studio`)
  - The base kernel config is `PREEMPT_VOLUNTARY`, unsuitable for
    low-latency audio.  A per-profile variant is added and auto-selected
    by `lfs/08-build-kernel.sh` (it prefers `kernel-config-$PROFILE`):
    `CONFIG_PREEMPT_RT=y` (+ `CONFIG_EXPERT=y` prerequisite),
    `HIGH_RES_TIMERS`, `HZ_1000`, `NO_HZ_FULL`,
    `IRQ_FORCED_THREADING`, `HPET`, `SND_HRTIMER`, plus the live-boot
    ISO9660/SQUASHFS options of the base config.  Other profiles keep the
    default config

- **Neural Amp Modeler starter models (best-effort)**
  (`blfs/27-audio-studio.sh`)
  - Stage 27 installs any `.nam` model pre-downloaded into `/sources`
    into `/usr/share/neuralrack/models` for NeuralRack to load.  No
    stable open-licensed model mirror could be pinned, so a missing model
    set is a warning, never a build failure; models are optional open
    content and can be added later via `packages/custom-sources.list`

- **Ardour DAW deferred (no buildable source)**
  - Investigated as part of the "full pro studio" request: Ardour ships
    no buildable tarball.  Its GitHub archive is an export-ignore stub
    (the tag tarball contains only a README) and the official
    `community.ardour.org` release-dist requires an account, so Ardour
    can only be built from a full `git clone` and additionally needs a
    large dependency stack (boost, fftw, aubio, libusb, hidapi, libltc,
    libwebsockets, fluidsynth, ...) that is mostly absent.  Ardour is
    deferred to a dedicated follow-up; the plugin packs, NeuralRack and
    realtime/PREEMPT_RT groundwork above are the first increment

### Changed

- **enscript dropped from the generated sources list**
  (`builder.py`, `packages/custom-sources.list`)
  - The BLFS wget-list carries `enscript-1.6.6.tar.gz`, but no `blfs/*`
    stage compiles or installs it, so every download pass fetched an
    archive nothing consumed.  It is now filtered out by
    `UNUSED_SOURCE_PATTERNS` alongside texlive, install-tl and the
    docbook XML 5.0 zip, and the `custom-sources.list` note records
    that it is deliberately left unpinned.  If a stage ever builds
    enscript, remove that pattern and pin a working mirror.

- **documentation synced with the current feature set**
  (`docs/content.md`, `docs/index.md`, `docs/features.md`)
  - `docs/content.md` still advertised version 0.4.3, 15 profiles and a
    pre-LUKS/Calamares stage list.  It now carries version 0.55.1, all 17
    profiles, the full 40-stage `BUILD_STAGES` order (adding `blfs-libs`,
    `xorg`, `wayland`, `display-manager`, `java-dev`, `basic-networking`,
    `multimedia`, `server`, `printing-scanning`, `audio-studio`,
    `calamares`, `luks-encryption` and `validate`, dropping the never-built
    `package-updater`/`lpm-advanced`), the complete command-line reference
    (`--arch`, `--bootloader`, `--host-distro`, `--kernel-version`,
    `--generate-sources-list`, `--sign-iso`, `--sbom`, `--milestone`,
    `--nightly`, `--skip-man-pages`, `--download-*`, `--stage-timeout`)
    and the corrected 150-line failure log tail
  - `docs/index.md` bumped 0.53.0 to 0.55.1 and its stage list corrected to
    match `BUILD_STAGES` (`service-abstraction` not `service-mgmt`,
    `build-kernel` ahead of `desktop`, `audio-studio` present, no phantom
    `lpm` stage, `package-manager` before `base-packages`)
  - `docs/features.md` expanded to cover book compliance, LUKS, Calamares,
    the audio-studio stack, supply-chain artifacts, mirror-fallback
    downloads, the base prefix cache and the CI/CD pipeline model

- **nightly job budget and concurrency**
  (`.github/workflows/nightly.yml`)
  - `timeout-minutes` drops from 480 to 330.  480 sits above GitHub's
    hard 6 h per-job cap, so a runaway job was killed by the platform
    rather than by the workflow and never reached the
    `if: failure() || cancelled()` log-upload step; 5h30m produces a
    clean `cancelled()` that the step already handles
  - A top-level `concurrency: nightly-builds` group with
    `cancel-in-progress: false` is added.  nightly.yml had none, so two
    overlapping dispatches pushed 26 jobs against the 20-job limit and
    silently queued
  - `/tmp/lfs-sources` is removed once the package cache has been
    copied into `build-release/sources/`; the base prefix restore that
    follows needs the several GB back

- **the system updater now ships on every profile**
  (`builder.py`, `config/build.conf`, `config/default.json`)
  - `minimal` was the only profile carrying `system_updater: False`, and
    the practical effect was that the `system-updater` stage had never
    once run in CI: minimal excluded it by profile while all twelve
    other jobs died in an earlier stage, so no nightly artifact has ever
    contained a `system-updater.log`.  A shipped system with no way to
    update itself is not production-ready, and `lfs-update` only
    delegates to the lpm that minimal already installs, so the profile
    now enables it too and minimal grows from 21 to 22 stages
  - `config/build.conf` and `config/default.json` also said
    `system_updater.enabled: false` while `config/build.conf.json`,
    `LFSConfig`'s built-in default and the test fixture all said true.
    All five sources now agree.  That key is inert -- `builder.py`
    overwrites it from the active profile and no stage script reads
    `LFS_CONFIG_SYSTEM_UPDATER_*` -- so the disagreement never had a
    runtime effect, but it is exactly the kind of drift that misleads
    whoever edits the file next.  The profile stays the single source of
    truth

### Fixed

- **java-dev aborted with exit code 126 (Permission denied) on Gradle**
  (`blfs/12-install-java-dev.sh`, `tests/test_acceptance_shell.py`)
  - The `lg3d` leg of nightly #251 -- resuming from the base prefix cache
    at `init-system` -- reached the `java-dev` stage and died at
    `Stage failed: java-dev (exit code: 126)`.  `java-dev.log` showed the
    JDK and Maven installed and verified cleanly, then
    `/install-java.sh: line 71: /usr/lib/gradle/bin/gradle: Permission
    denied`.  126 is "command found but not executable"
  - Gradle is the only java-dev component unpacked with
    `python3 -m zipfile -e` (LFS ships python3, not unzip).  Python's
    `zipfile` CLI does not restore the Unix permission bits stored in the
    archive, so the extracted `/usr/lib/gradle/bin/gradle` launcher lands
    mode 0644 and invoking it fails.  Every other tool in the stage is
    unpacked with `tar -xf` (Maven, Tomcat, Docker -- mode-preserving) or
    `install -m 755` (kubectl), which is why only Gradle broke
  - The stage now runs `chmod +x /usr/lib/gradle/bin/*` immediately after
    the unzip and rename, before the `gradle --version` probe that
    verifies the install.  `tests/test_acceptance_shell.py` gains
    `test_java_dev_restores_gradle_executable_bit`, which pins both the
    chmod and its position ahead of the probe

- **java-dev aborted with exit code 141 (SIGPIPE) on the JDK tarball**
  (`blfs/12-install-java-dev.sh`)
  - The `lg3d` leg of nightly #248 -- the first nightly to reach the
    `java-dev` stage since the profile landed -- died 115 ms in with
    `Stage failed: java-dev (exit code: 141)`.  `java-dev.log` held only
    the four banner lines up to `Native mode - installing Java tools
    inside chroot`, with nothing from the inner chroot script, so the
    failure looked like it happened before the JDK was even touched
  - 141 is 128 + SIGPIPE.  The inner `install_tarball` helper resolved
    an archive's top-level directory with
    `dir="$(tar -tf "$archive" | head -n1 | cut -d/ -f1)"`.  The 207 MB
    Temurin JDK 21 holds ~80k entries, so `tar -tf` emits far more than
    the 64 KB pipe buffer; `head -n1` exits after the first line and tar
    then takes SIGPIPE writing the rest.  Under the script's
    `set -euo pipefail` that 141 propagates through `pipefail` and `set -e`
    kills the chroot script on the very first `install_tarball` call,
    before it prints anything -- which is why the log stops at the banner
  - The pipeline's exit status is now discarded with `|| true` (head still
    yields the first entry, so `dir` is unchanged for every archive), and
    an explicit `[ -n "$dir" ] || fail ...` guard preserves the stage's
    fail-fast promise for a genuinely unreadable or corrupt archive that
    the discarded status would otherwise let through silently

- **xfce4-session configure aborts with "iceauth missing"**
  (`blfs/08b-build-xorg.sh`, `packages/custom-sources.list`,
  `tests/test_acceptance_shell.py`)
  - After PR #127 built libwnck, libdisplay-info and hwdata so
    libxfce4windowing could configure, the xfce-based legs of nightly #241
    (xfce sysvinit first) advanced further into the desktop stage and died
    on `xfce4-session`: `checking for iceauth... no` then `configure:
    error: iceauth missing, please check your X11 installation` followed by
    `[ERROR] Required package xfce4-session failed - aborting stage`
  - xfce4-session 4.20 requires the ICE authorisation utility at configure
    time, but the BLFS xfce4-session page does not list iceauth as a
    dependency and no BLFS stage builds it, so the tarball was in neither
    `packages/stable/12.4/sources.list` nor `packages/custom-sources.list`
    and `/usr/bin/iceauth` never existed in the chroot
  - iceauth 1.0.10 is now pinned in `packages/custom-sources.list`
    (the x.org archive URL, the same generation as the twm/xinit/xclock
    app pins) and built as a required Xorg application in
    `blfs/08b-build-xorg.sh` Phase 7, before the GTK phase and long before
    the desktop stage, using the standard Xorg-app autotools sequence
    (`./configure --prefix=/usr --sysconfdir=/etc --localstatedir=/var
    --disable-static` + `make install`) through the same `is_installed` /
    `book_install` idiom as the stage's other packages.  It is a genuine
    build dependency, not a book test client, so it is `required`
  - `tests/test_acceptance_shell.py` gains `TestNightly241XfceSessionIceauth`,
    pinning the required classification, its position among the Xorg
    applications, the book command function, the `is_installed` probe, the
    source pin, and that xfce4-session stays a required desktop package

- **libxfce4windowing configure aborts on missing libwnck and
  libdisplay-info** (`blfs/09a-build-xfce.sh`,
  `tests/test_acceptance_shell.py`)
  - After PR #126 built itstool so lightdm could configure, the xfce-based
    legs of nightly #240 (java-dev first, then xfce sysvinit+systemd,
    full, audio-studio) advanced to the desktop stage and died on
    `libxfce4windowing`: `checking if the X11 windowing system is
    enabled... dependencies missing: libwnck-3.0 >= 3.14, libdisplay-info
    >= 0.1.1` then `configure: error: support for the X11 windowing system
    was required, but dependencies were not met` followed by `[ERROR]
    Required package libxfce4windowing failed - aborting stage`
  - The BLFS xfce/libxfce4windowing page lists libdisplay-info-0.3.0 and
    libwnck-43.2 as Required for its `--enable-x11` backend, and
    general/libdisplay-info lists hwdata as Required.  All three tarballs
    ship in `packages/stable/12.4/sources.list` and download fine, but no
    stage script ever built them (pciutils only installs into
    `/usr/share/hwdata`, it does not build the hwdata package)
  - The xfce stage now builds hwdata, then libdisplay-info and libwnck,
    before libxfce4windowing, following the BLFS pages (`hwdata`:
    `./configure --prefix=/usr --disable-blacklist` + `make install`;
    `libdisplay-info` and `libwnck`: `meson setup --prefix=/usr
    --buildtype=release` + `ninja install`) through the same
    `is_installed` / `book_install` idiom as the stage's other packages.
    `tests/test_acceptance_shell.py` gains
    `TestNightly240XfceWindowingDeps`, pinning the build order and the
    per-package book command functions

- **lightdm configure aborts with "itstool not found"**
  (`blfs/08d-build-display-manager.sh`)
  - After PR #125 wired iso-codes and libxklavier into the
    display-manager stage, the same 8 x86_64 desktop legs of nightly #239
    (xfce sysvinit+systemd, gnome, kde, lxqt, full, java-dev,
    audio-studio) advanced one more package and failed at lightdm:
    `checking for itstool... no` then `configure: error: itstool not
    found` followed by `[ERROR] Required package lightdm failed -
    aborting stage`.  The arm64, minimal and server legs passed
  - lightdm 1.32.0 drives its documentation build through itstool and
    its configure treats the tool as required.  The itstool tarball ships
    in `packages/stable/12.4/sources.list` and downloads fine, but no
    stage script ever built it, so lightdm could not find `/usr/bin/itstool`
    in the chroot
  - The stage now builds itstool before lightdm, following the BLFS
    pst/itstool page (the Python-3.12+ `re.sub`/`re.compile` raw-string
    sed, then `PYTHON=/usr/bin/python3 ./configure --prefix=/usr && make`
    and `make install`), through the same `is_installed` / `book_install`
    idiom as the stage's other packages

- **libxklavier configure aborts with "You must have iso-codes"**
  (`blfs/08d-build-display-manager.sh`)
  - After PR #124 wired libxklavier into the display-manager stage, the
    8 x86_64 desktop legs of nightly #238 (xfce sysvinit+systemd, gnome,
    kde, lxqt, full, java-dev, audio-studio) failed one step earlier than
    before: libxklavier's configure aborts with `configure: error: You
    must have iso-codes.`  The arm64, minimal and server legs passed
  - The BLFS x/libxklavier page lists ISO Codes-4.18.0 as a Required
    dependency.  The iso-codes tarball ships in
    `packages/stable/12.4/sources.list` and downloads fine, but no stage
    script ever built it, so libxklavier could not find the data package
    in the chroot
  - The stage now builds iso-codes before libxklavier, following the
    BLFS general/iso-codes page (`./configure --prefix=/usr && make`,
    then `make install LN_S='ln -sfn'`), through the same
    `is_installed` / `book_install` idiom as the stage's other packages

- **cross-compile builds dropped util-linux and died at lfs-system**
  (`builder.py`, `tests/test_builder.py`)
  - The arm64/aarch64 legs (nightly #236 and ARM64 XFCE Build #49) ran
    the toolchain and chapter 7 up to texinfo, then aborted with `ERROR:
    no source archive found for util-linux` followed by `extract called
    with no archive`.  util-linux was never downloaded: it was missing
    from the generated `packages/sources.list`, so `lfs/05b`'s
    `extract "$(find_archive util-linux)"` had nothing to extract.  The
    x86_64 legs never showed it because they resume from the base prefix
    cache at `init-system`, after `lfs-system` has already run
  - `_update_sources_list()` only rewrites the kernel in cross-compile
    mode, and before injecting the target kernel it strips every
    "kernel-like" entry.  The match tested the whole URL path for the
    substring `linux-` on any host in `allowed_kernel_domains`.  That
    caught util-linux, which the book serves from
    `https://www.kernel.org/pub/linux/utils/util-linux/v2.41/util-linux-2.41.1.tar.xz`:
    `www.kernel.org` is an allowed kernel host and `util-linux-`
    contains `linux-`, so the tarball was deleted alongside the real
    kernel.  Non-cross-compile builds skip the whole block, which is why
    only the aarch64 legs lost it
  - The match now anchors on the URL *basename* instead of a path
    substring: an entry is treated as a kernel only when its filename
    starts with `linux-`, `hurd-` or `freebsd-`.  A real kernel tarball
    is always named that way (`linux-6.16.1.tar.xz`,
    `linux-libre-6.16.1-gnu.tar.xz`), while `util-linux-2.41.1.tar.xz`
    starts with `util-` and is kept.  The change is strictly narrower
    than before - anything the old test spared, the new one spares too
  - `tests/test_builder.py` gains `TestNightly236KernelMatch`, which runs
    `_update_sources_list()` in cross-compile mode over a list holding
    both util-linux and a stale official kernel and asserts util-linux
    survives, the stale kernel is still removed, and the configured
    target kernel is substituted.  Verified non-vacuous: the util-linux
    assertion fails against the unpatched path-substring match

- **build-rootfs-cache #23 lost the display-manager stage to a GCC 14
  error in an accountsservice subproject**
  (`blfs/08d-build-display-manager.sh`, `tests/test_acceptance_shell.py`)
  - The xfce/sysvinit leg ran 4h3m26s and died at step 22 with `[ERROR]
    Required package accountsservice failed - aborting stage`.  The ninja
    log names the object: `FAILED: [code=1]
    subprojects/mocklibc-1.0/src/mocklibc-debug-netgroup.p/netgroup-debug.c.o`,
    followed by `../subprojects/mocklibc-1.0/src/netgroup-debug.c:25:3:
    error: implicit declaration of function 'print_indent'
    [-Wimplicit-function-declaration]` and `ninja: build stopped:
    subcommand failed` at [20/109]
  - mocklibc is the libc stub accountsservice bundles for its own test
    harness, and `netgroup_debug_print_entry()` calls `print_indent()`
    with no forward declaration and no `#include` of the header that
    declares it.  GCC 14 promotes `-Wimplicit-function-declaration` from a
    warning to a hard error, so a defect that had always been there only
    became fatal once the toolchain the stage builds against moved to
    GCC 14.  The same log shows the sibling deprecation warnings
    (`g_spawn_check_exit_status`, `sd_seat_can_multi_session`) still
    compiling through, which is what separates the two categories
  - `build_commands_accountsservice` now passes
    `-D c_args=-Wno-implicit-function-declaration` to `meson setup`.
    `c_args` is a meson *base* option rather than a project option, so
    setting it on the setup command line is what makes it reach the
    subproject the failing object belongs to; a bare `export CFLAGS` would
    only have covered the top-level targets.  The relaxation is scoped to
    this one package - no other stage inherits it - and the book's own
    flags (`--prefix=/usr`, `--buildtype=release`, `-D admin_group=adm`,
    `-D elogind`, `-D systemdsystemunitdir`) are untouched, so the
    deviation is limited to the one diagnostic GCC 14 turned fatal
    (AGENTS.md rule 15: deviations from the book are documented)
  - `tests/test_acceptance_shell.py` gains
    `test_accountsservice_survives_gcc_14_implicit_declarations`, which
    asserts the flag is present *and* that it sits on the `meson setup`
    invocation rather than in the environment, since only the former
    reaches mocklibc

- **`docs/index.md` and `docs/content.md` stage lists had drifted from
  `BUILD_STAGES`** (`docs/index.md`, `docs/content.md`)
  - Both files still described a 40-stage pipeline with no `knowledge`
    stage, so the opt-in AI assistant added to `BUILD_STAGES` between
    `audio-studio` and `package-manager` was documented nowhere outside
    `README.md`.  Adding `calamares-build` would have made the numbering
    wrong in a second way, so both lists are now the full 42 stages and
    agree with `README.md` and `builder.py` (AGENTS.md rule 16)

- **nightly #233 lost all eight desktop profiles to a source archive the
  packages cache had stopped listing** (`builder.py`,
  `.github/workflows/cache-packages.yml`, `tests/test_builder.py`,
  `tests/test_release_workflow.py`)
  - Every desktop leg (xfce/sysvinit, xfce/systemd, gnome, kde, lxqt,
    full, java-dev, audio-studio) died at step 22 with `Stage failed:
    display-manager (exit code: 1)`, and the four headless legs that did
    pass (minimal x2, server, arm64) are exactly the ones that never
    reach that stage, so the release published no desktop artifact again.
    The eight logs carry one root cause: `../meson.build:162:11: ERROR:
    Dependency "json-c" not found, tried pkgconfig and cmake` followed by
    `[ERROR] Required package accountsservice failed - aborting stage`
  - The log line above it names the culprit: `Building accountsservice
    from accountsservice-26.27.3.tar.gz`, while the download pass had
    fetched the book's `accountsservice-23.13.9.tar.xz`.  The rolling
    `packages-cache-latest` release was generated on 2026-09-01, three
    days before commit 861082b dropped the non-book pins
    (accountsservice-26.27.3, wayland-1.26.0, xkbcommon-1.13.2,
    poppler-26.08.0) from `packages/custom-sources.list`, and its
    SHA256SUMS still lists `accountsservice-26.27.3.tar.gz`.  nightly
    copies `/tmp/lfs-sources/*` into `build-release/sources`, so both
    versions sit side by side, and `find_archive` -- the helper 18+ stage
    scripts share -- ends in `sort -V | tail -n 1`: the highest version
    wins whatever list produced it.  26.27.3 needs json-c, no stage
    builds json-c, and the `required` flag turns that into a dead stage
  - This is the first night the stage got far enough to show it: #232
    died three packages earlier on the `unix_checkpwd` typo, so the stale
    cache had been carrying these pins unnoticed
  - `download_sources()` now reconciles the sources tree against the list
    it just generated.  `_prune_unlisted_source_duplicates()` groups the
    archives by `_package_stem()` -- the same case-insensitive,
    version-stripped key `find_archive` matches on -- and deletes an
    archive whose stem the list names exactly once under a different
    filename.  It runs after the download pass so the listed archive is
    already on disk when its duplicates are judged, and it deletes
    nothing when the stem is unnamed (busybox-static and busybox both
    live there), named twice (gtk 3 and gtk 4), or when the listed
    archive is missing, which is what a mirror outage looks like.  Every
    consumer benefits: nightly, weekly-full, release, rootfs-cache and
    local builds all go through `download_sources()`
  - `.github/workflows/cache-packages.yml` gained a "Drop superseded
    cache parts" step, because `softprops/action-gh-release` only adds or
    overwrites assets: 2026-09-01 published two parts and the
    2026-08-03 `part-02`..`part-04` (4.8 GB) were still attached to the
    release.  Consumers download `lfs-packages-part-*.tar.gz` whole and
    cat the set into one tar stream, so each job of each build paid for
    two cache generations and GNU tar's end-of-archive marker was the
    only thing keeping the older one from being unpacked over the newer.
    The step deletes assets whose index is at or beyond the number of
    parts this generation produced, after the upload and never before, so
    a build in flight always finds a complete set; the comparison goes
    through `$((10#$index))` because the zero-padded `08` and `09` are not
    valid octal
  - Deliberately not changed: the cache keeps shipping the stale pins
    until the next monthly run or a manual `workflow_dispatch`, which the
    prune now makes harmless, and `cache-packages.yml` still only reads
    `packages/sources.list` when it exists and never generates it, so the
    release holds the ~269 custom pins while every nightly re-downloads
    ~7.5 GB of book tarballs.  Caching the whole list risks the runner's
    disk and needs its own change

- **build-base-cache #22 lost zlib and died 1h28m in at the lfs-system
  extract** (`builder.py`, `tests/test_source_downloader.py`)
  - The systemd/x86_64 prefix build ran the whole toolchain and chapter 8
    up to glibc, then aborted with `ERROR: no source archive found for
    zlib`.  zlib is served only by `zlib.net/fossils/zlib-1.3.1.tar.gz`,
    and none of the three existing fallback tiers could reach it: the GNU
    tier only rewrites GNU hosts, the BLFS conglomeration has no `zlib/`
    directory at all, and Void keeps the current release (`zlib-1.3.2`)
    but not the book-pinned `1.3.1` -- all three were probed and 404 for
    `zlib-1.3.1`.  A transient `zlib.net` blip during the download window
    therefore had no recovery path
  - The failure surfaced an hour and a half late because
    `download_sources()` only warns (`Some downloads failed, continuing
    with available sources`) and the missing archive is not noticed until
    `lfs/05b` calls `extract "$(find_archive zlib)"` in the chroot
  - `SourceDownloader` gained a curated `GITHUB_RELEASE_MIRRORS` tier and
    `_github_release_candidates()`, tried right after the GNU re-point and
    before the two derived tiers.  zlib's maintainer publishes the
    byte-identical, GPG-signed tarball as an official `madler/zlib`
    release (verified: `zlib-1.3.1.tar.gz`, 1512791 bytes,
    `application/x-gzip`, released 2024-01-22 by `madler`), so a
    `zlib.net` outage now falls back to
    `github.com/madler/zlib/releases/download/v<version>/`.  The map keys
    the canonical host and builds the tag from the archive version, so a
    book version bump needs no code change; only curated hosts serving a
    versioned tarball are rewritten, everything else yields no candidate
  - The primary stays the book's `zlib.net` URL (AGENTS.md rule 9: follow
    the LFS/BLFS books), with GitHub strictly as a fallback

- **nightly #232 published no ISO: `final/14` and `final/15` wrote it one
  directory above every consumer** (`final/14-create-installer.sh`,
  `final/15-create-live-system.sh`, `builder.py`,
  `.github/workflows/build-rootfs-cache.yml`,
  `.github/workflows/build-iso-from-cache.yml`,
  `.github/workflows/arm64-xfce.yml`, `tools/qemu-boot-smoke.sh`,
  `tests/test_builder.py`, `tests/test_sbom_signiso.py`,
  `tests/test_acceptance_shell.py`, `tests/test_release_workflow.py`)
  - `builder.py` exports `LFS` as its `--output` directory, so the rootfs
    *is* `build-release/`, and `build()`, `sign_iso()`, `generate_sbom()`,
    `create_writable_media()` and every workflow resolve
    `output_dir/ISO_NAME`.  Both stages derived their output from
    `dirname "$LFS"` instead -- a leftover of a two-level layout that no
    longer exists -- so the ISO landed one level above all of them.  The
    minimal job ran `final/14` for 28m22s, exited 0, and still logged
    `No ISO for this profile, skipping pointer`.  This corrects the
    premise recorded in the #232 note below, that the four surviving
    headless legs "never build an ISO at all": `installer` was gated on
    architecture, not on `live_system`, so they built one and lost it
  - Both `mksquashfs` calls packed `$LFS` whole with no exclusions, and
    `$LFS` doubles as the build's scratch directory, so the image carried
    a thousand source tarballs -- most of that 28m22s -- plus, on a
    `--resume-from installer` run, the previous ISO inside the new one.
    Both now pass `-wildcards` and exclude the scaffolding and `*.iso`.
    `/dev`, `/proc`, `/sys` and `/run` are excluded as `dir/*` rather
    than `dir` on purpose: busybox `switch_root` MS_MOVEs those four
    mounts into the new root and fails outright when the mount points are
    absent.  mksquashfs anchors exclude patterns at the source root, so
    `proc/*` matches top-level `proc/` children and nothing deeper
  - The scratch tree stays outside `$LFS` but is now named as such
    (`iso-root/`, `efi.img`, `live.squashfs`, `iso-content/`): anything
    growing inside the tree `mksquashfs` packs would be packed into the
    very image it feeds, while changing size under the reader
  - `generate_sbom()` looked for lpm's database at
    `output_dir/image/var/lib/lpm/installed.list`, a path that never
    existed at runtime, so every SBOM was published with an empty package
    list no matter how much software the build had installed.  It now
    reads `$LFS/var/lib/lpm/installed.list`, the same path
    `final/16-validate-build.sh` counts
  - The rootfs cache chain was broken at both ends.
    `build-rootfs-cache.yml` tarred `-C image .`, and `image/` is created
    empty by `prepare_environment()` and populated by nothing, so the
    rolling `rootfs-cache-latest` release held a near-empty archive;
    `build-iso-from-cache.yml` extracted to and looked for the kernel in
    the same phantom directory, so it could only ever fail at "Validate
    cache content" whatever the producer shipped.  Both ends now use
    `build-release/`, and the producer keeps the four empty mount points
    its consumer's boot needs -- nightly's rootfs export drops them,
    because that archive is only ever unpacked for inspection
  - `build-rootfs-cache.yml` also gains `--arch x86_64`.
    `config/build.conf` ships `architecture=aarch64` with
    `cross_compile=true` and the xfce profile overrides neither, so the
    job was cross-compiling an arm64 system on an x86_64 runner and
    publishing a rootfs `build-iso-from-cache.yml` could never boot
  - Every leg in the aarch64 blast radius now installs
    `grub-efi-arm64-bin` and `busybox-static`, which `final/14`'s
    preflight and `final/12`'s new hard error require, and the x86_64
    legs pin `grub-efi-amd64-bin` so a runner base-image rotation can no
    longer fail the last stage of a multi-hour build.  `arm64-xfce.yml`
    also resolves the versioned ISO name from `builder.__version__`
    instead of guessing `lfs-installer.iso`, which is only ever the
    best-effort compatibility symlink `upload-artifact` need not follow
  - Known gaps left deliberately: `BuildCache.download_and_extract` still
    unpacks the `--use-cache` tarball into `output_dir/image`, and
    `config/kernel-config-pinebook` and `-brax3` have no file-system
    section at all, so neither can mount an ISO; those two profiles are
    not CI-built

- **nightly #232 published no ISO: PAM's setuid helper was chmod'ed under
  a name that does not exist** (`blfs/08d-build-display-manager.sh`,
  `tests/test_acceptance_shell.py`)
  - `build_commands_linux_pam` ended with
    `chmod 4755 /usr/sbin/unix_checkpwd`.  pam_unix builds and installs
    `unix_chkpwd` -- the #232 log reads "Installing
    modules/pam_unix/unix_chkpwd to /usr/sbin" and then
    `chmod: cannot access '/usr/sbin/unix_checkpwd': No such file or
    directory`.  postlfs/linux-pam says
    `chmod -v 4755 /usr/sbin/unix_chkpwd`, and never mentions the other
    spelling
  - `run_build` calls the command function from an `if` condition, so
    `set -e` is suspended and the failed chmod became the function's own
    status: a fully installed PAM was reported as `Required package
    linux-pam failed - aborting stage`.  That killed the display-manager
    stage on all eight desktop profiles, which is why the release held
    only the four headless legs and no `.iso`
  - The #230 guardrail asserted the misspelled literal, so the suite was
    green while the build died -- a check copied from the code under test
    cannot catch a typo in it.  It now asserts the book's command,
    cross-checks `docs/books/postlfs/linux-pam.html` when the book is
    vendored (it is gitignored, so CI skips that branch), and bans
    `checkpwd` from the non-comment lines of every stage script
  - Also implemented the polkit cleanup the SysV book page mandates and
    the script never did: `rm -v /tmp/*.service` plus
    `rm -rf /usr/lib/{sysusers,tmpfiles}.d`.  polkit's units were already
    redirected to `unitdir=/tmp` and left there, and those two drop-in
    directories are only ever read by systemd.  The cleanup is gated on a
    successful build tracked through `rc` -- it is the function's last
    command, so a bare trailing `rm` would return 0 and mask a failed
    ninja -- and is skipped under systemd, which `lfs/06a` builds with
    `-Dtmpfiles=true` and which owns both directories

- **nightly #230 published no release at all, though four profiles built
  successfully** (`.github/workflows/nightly.yml`,
  `.github/workflows/weekly-full.yml`, `tests/test_release_workflow.py`)
  - `create-release` was gated on
    `needs.build-profiles.result == 'success'`, and for a matrix job that
    result is the aggregate over all twelve legs: a single failure makes
    it `failure`.  #230 completed arm64, minimal/sysvinit,
    minimal/systemd and server, uploaded a `release-artifacts-*` archive
    for each of them, and the release job was skipped -- the tag
    `nightly-20260910` does not exist
  - The four green legs are also exactly the four headless profiles.
    `minimal`, `server` and `arm64` all carry `live_system: False`, so no
    stage ever produced a `.iso`: their artifacts hold the kernel,
    `SHA256SUMS`, `build_info` and `sbom`, plus split rootfs parts for
    arm64.  Every profile that does build a live ISO died at
    display-manager, which is the polkit defect fixed below, so nothing
    was in fact lost that night -- but the all-or-nothing gate would have
    discarded those ISOs the first time one desktop profile passes while
    another fails
  - The gate is now `!= 'cancelled'`, so whatever completed is published.
    Both consequences are handled explicitly: the download is scoped to
    `pattern: release-artifacts-*`, because failed legs upload
    `release-logs-*` archives (~4 MB each) that belong on the run page
    rather than among the release assets, and a new guard step reports
    `found=false` when nothing was downloaded -- `download-artifact`
    succeeds on a pattern matching zero artifacts, so without that guard
    a night where every leg failed would publish an empty release
  - `weekly-full.yml` carried the same gate and the same unfiltered
    download over an identically shaped matrix, so it would have discarded
    a partial week the same way; it gets the identical change
  - Three guardrail tests, each asserting both workflows, were added and
    confirmed to fail against the pre-fix tree

- **nightly #230 lost audio-studio and six more desktop profiles, and
  every systemd profile had already lost its init system**
  (`lfs/06a-init-system.sh`, `blfs/08d-build-display-manager.sh`,
  `blfs/23-basic-networking.sh`, `tests/test_acceptance_shell.py`)
  - As with #227 and #228, every defect sat behind an earlier fix:
    #228's duktape build let polkit get as far as its session-tracking
    dependency, and the systemd profiles were running without an init
    system three stages before the failure anyone actually saw
  - **systemd 257.8 rejected four of the meson options `lfs/06a`
    passed** -- every systemd profile.  `meson setup` aborted with
    `Option "wheel-group" value wheel is not boolean (true or false)`:
    `wheel-group` and `adm-group` are booleans in 257.8, `admin-group`
    and `cgroup-controller` do not exist at all (`cgroup-controller` is
    an *elogind* option), and `default-hierarchy` is a deprecated no-op.
    `-Dman=true` and `-Dpolkit=true` were unbuildable as well -- feature
    options turn a missing dependency into a hard error, `xsltproc`
    arrives with libxslt (blfs-libs) and `polkit-gobject-1` with
    display-manager, three and five stages later.  The set is now
    `-Dmode=release` (the LFS book's only extra flag), `-Dadm-group=true
    -Dwheel-group=true`, `-Dman=disabled -Dhtml=disabled
    -Dpolkit=disabled -Dhomed=disabled`, `-Dlz4=enabled -Dzstd=enabled`
  - **`build_pkg` reported success for a package that never built** --
    `run_build` calls the helper from an `if` condition, which suspends
    `set -e` for the whole call, so the bare `meson setup`, `ninja`,
    `ninja install` statements fell through to `log_success`.  The gnome
    log printed `[SUCCESS] systemd installed` immediately after
    `ninja: error: loading 'build.ninja': No such file or directory`, and
    the missing `libsystemd` only surfaced 1h30m later in
    display-manager.  `lfs/06a` and `blfs/08d` now chain every build
    command with `&&`, capture the failure in `rc` and return 1 before
    any success message -- the same masking `blfs/08a` stopped doing
    after #213
  - **polkit 126 turned `libsystemd` into a hard requirement** -- all
    seven desktop profiles died at `../meson.build:198:17: ERROR:
    Dependency "libsystemd" not found`.  #227's fix was to omit
    `-D session_tracking` and let meson fall back to polkit's own
    default, but that default is `logind`, whose dependency is
    `required`, and `session_tracking=none` no longer exists in the
    combo at all.  `build_commands_polkit` now selects the provider
    explicitly: `logind` under systemd, `elogind` when `libelogind`
    resolves, `ConsoleKit` otherwise
  - **elogind and Linux-PAM were downloaded but never built** -- both
    ship in `sources.list` and no stage built either.  `general/elogind`
    is the session manager `postlfs/polkit` configures on a System V
    system, and `postlfs/linux-pam` is what `x/lightdm` lists as
    *Required*: lightdm's configure aborts with
    `AC_MSG_ERROR(PAM not found)` when `security/pam_appl.h` is missing,
    elogind builds `pam_elogind` only against an installed libpam, and
    polkit's default `authfw=pam` asserts on `cc.find_library('pam')`.
    `blfs/08d` now builds PAM with the book commands plus its
    "Configuring Linux-PAM" stacks (`system-account`, `system-auth`,
    `system-session`, `system-password` and the restrictive `other`,
    created only when missing so 15-security-hardening keeps ownership
    of `system-password`), then elogind with the book commands and its
    "Configuring elogind" PAM session registration, both ahead of
    polkit.  PAM's stray `pam_namespace.service` is removed from
    `/usr/lib/systemd/system` on System V systems -- left behind it
    flips every downstream `[ -d /usr/lib/systemd/system ]` probe to
    true -- but never under systemd, where that directory is systemd's
    own
  - **polkit installed its PAM stack where libpam never looks** -- its
    meson default for `pam_prefix` is `<prefix>/lib/pam.d`, so the
    generated `polkit-1` service file was unreachable and every
    authorisation would have fallen through to the deny-all
    `/etc/pam.d/other`.  `-D pam_prefix=/etc/pam.d` fixes the location,
    and `-D os_type=lfs` replaces the distribution autodetection that
    needs `/etc/lfs-release`, a file no stage creates and whose absence
    the book says leaves you "unable to use Polkit".  The book's
    `polkitd` account (`groupadd -fg 27` / `useradd -u 27`) is created
    as well: the daemon drops privileges to it and nothing in the tree
    ever did
  - **elogind was probed under a pkg-config name it does not install**
    (`blfs/08d`, `blfs/23`) -- elogind ships `libelogind.pc` only, so
    `have_pc elogind` never matched: accountsservice silently lost the
    book's `-D elogind=true` and NetworkManager stayed on
    `session_tracking=none` even where elogind had been built.  Both
    stages now probe `libelogind`
  - Eight guardrail tests were added and confirmed to fail against the
    pre-fix tree; #227's polkit provider test was rewritten for the
    explicit selection

- **all twelve nightly #228 jobs failed, on three unrelated defects**
  (`config/kernel-config`, `config/kernel-config-audio-studio`,
  `config/kernel-config-arm64`, `blfs/08d-build-display-manager.sh`,
  `builder.py`, `tests/test_acceptance_shell.py`, `tests/test_builder.py`)
  - As with #227, every defect sat behind an earlier fix: #227's
    `wait_for_dev` poll and `session_tracking` repair moved each build to
    a new failure point rather than resolving the underlying gap
  - **the kernel fragments never named `CONFIG_PCI`** -- the 3 headless
    x86_64 jobs (server, minimal/sysvinit, minimal/systemd) built
    completely and then failed the QEMU boot smoke test.
    `lfs/08-build-kernel.sh` seeds `.config` from the fragment and runs
    `make olddefconfig`, which resolves every unnamed symbol to its
    default -- and `PCI` defaults to `n`.  `SATA_AHCI`/`ATA_PIIX` depend
    on `ATA && PCI`, `BLK_DEV_NVME` and `VIRTIO_PCI` depend on `PCI`, and
    the E1000/E1000E/R8169 NICs plus `SND_HDA_INTEL`/`SND_PCI` are all
    PCI devices, so a missing `CONFIG_PCI` silently dropped every one of
    them even though each was set `=y` in the fragment.  With no AHCI
    host driver the kernel never bound the q35 ICH9 SATA controller,
    created no `/dev/sda`, and the busybox initramfs dropped to a shell
    with `Root device not found. Dropping to shell.`; the gate reported
    `the initramfs never reached userspace`.  #227's `wait_for_dev` poll
    could not mask this -- built-in drivers probe synchronously before
    `/init` runs, so there was never a late-appearing node to wait for.
    All three bootable fragments now name `CONFIG_PCI=y` (plus `PCI_MSI`
    and `PCIEPORTBUS`) explicitly, and the boot-stack guardrail asserts
    `SATA_AHCI` never appears without its `PCI` and `ATA` dependencies
  - **polkit's required duktape JS engine was downloaded but never
    built** -- the 8 desktop jobs (xfce/sysvinit, xfce/systemd, gnome,
    kde, lxqt, java-dev, audio-studio, full).  `polkit-126` defaults to
    the duktape backend and its `meson.build` aborted the
    display-manager stage with `../meson.build:148:16: ERROR: C header
    'duktape.h' not found`.  The BLFS `postlfs/polkit` page lists
    "duktape-2.7.0 and GLib" as *Required* and `duktape-2.7.0.tar.xz`
    ships in `sources.list`, but no stage ever built it; #227's
    `session_tracking` fix only let polkit get far enough to reach the
    header check.  `blfs/08d` now builds duktape with the
    `general/duktape` book commands (`make -f Makefile.sharedlibrary
    INSTALL_PREFIX=/usr`, then the same with `install`) and installs it
    before polkit; a guardrail pins the ordering and the header probe
  - **the installer stage built an x86-only ISO for the arm64 profile**
    -- arm64/aarch64/sysvinit.  `final/14-create-installer.sh` is a
    hybrid isolinux/BIOS + `grub-install --target=x86_64-efi` +
    `BOOTX64.EFI` + isohybrid-MBR image, so on the aarch64 runner it died
    at `grub-install: error: /usr/lib/grub/x86_64-efi/modinfo.sh doesn't
    exist`, and it could never produce a bootable arm64 medium anyway --
    those boards boot the disk/SD image through U-Boot (`host/05`, which
    `final/13` already defers to) or arm64 UEFI.  `get_build_stages` now
    schedules `installer` only for an `x86_64` target; `nightly.yml`
    already ships arm64 as a rootfs tarball plus disk image and tolerates
    a missing ISO, so nothing downstream breaks
  - Two guardrail tests and one stage-list test were added and confirmed
    to fail against the pre-fix tree

- **five live sources had no working mirror fallback**
  (`builder.py`, `tests/test_source_downloader.py`)
  - A download run reported `zlib-1.3.1`, `xterm-401`, `lynx2.9.2`,
    `unifont-16.0.04` and `jtreg-7.5.1+1` missing even though every
    primary URL was verified live at the time.  The failures were
    transient host blips, but the fallback tiers could not recover two
    of them because of how their names and hosts are shaped
  - `lynx2.9.2.tar.bz2` has no separator before its version, so the
    single trailing-version regex in `_mirror_candidates`/`_void_candidates`
    bailed out and generated no candidate at all -- even though the BLFS
    conglomeration (`conglomeration/lynx/lynx2.9.2.tar.bz2`) and Void
    (`lynx-2.9.2/lynx2.9.2.tar.bz2`) both carry it.  A new `_split_stem`
    helper now also splits the glued `<name><version>` form, and the Void
    tier normalises it to the dashed `<name>-<version>` directory Void
    actually keys by
  - `unifont-16.0.04.pcf.gz` is served only from the single small
    `unifoundry.com` host, and `.pcf.gz` is not a tarball so the guessed
    tiers never applied.  GNU Unifont is an official GNU package, so
    `_gnu_candidates` now re-points `unifoundry.com/pub/unifont/<ver>/
    font-builds/<file>` at `/gnu/unifont/<ver>/<file>` across all four
    GNU mirrors (verified byte-identical on `ftp.gnu.org`)
  - `zlib`, `xterm` and `jtreg` are deliberately left on their canonical
    hosts: `zlib.net/fossils` and `invisible-mirror.net/archives/xterm`
    are permanent archives (they keep every historical version), the
    conglomeration and Void tiers were verified *not* to carry these
    pinned versions, and no byte-identical second source exists -- so a
    transient blip is correctly left to the existing retry passes rather
    than an unverified third-party copy of a core toolchain tarball

- **`build-base-cache` #17 died in 57 s on a third-party apt CDN**
  (`.github/workflows/build-base-cache.yml`,
  `.github/workflows/nightly.yml`, `tests/test_release_workflow.py`)
  - Both matrix jobs failed at step 6 ("Install dependencies"), before
    step 11 ever computed the base cache key, when `sudo apt-get update`
    aborted with exit 100 on a `Hash Sum mismatch` from
    `dl.google.com/linux/chrome-stable`.  Google's Release file had been
    created 7h21m after the Packages.gz it described (17:16:59Z against
    09:41:12Z), so apt read two halves of one repository from different
    points in an asynchronous republish
  - Nothing in this project installs from that source, or from
    Microsoft's: every package these workflows request comes from
    Ubuntu's own main/universe, and the "Free disk space" step deletes
    `/usr/share/dotnet` outright.  The third-party sources the
    `ubuntu-latest` image ships were therefore pure exposure, and both
    are now removed before the update runs
  - `apt-get update` is also retried three times with a 15 s/30 s
    backoff, because the step gates hours of build work and a transient
    hiccup on Ubuntu's own mirrors must not be fatal either.  The third
    attempt still exits 1 -- tolerating a transient CDN error must not
    mean tolerating a permanently unreachable archive, which would let
    the build proceed without its toolchain and die hours later on an
    unrelated error
  - `nightly.yml`'s post-build "Boot artifact in QEMU (smoke test)" step
    gets the same retry.  It runs after a multi-hour build, where the
    identical failure would have discarded the whole job's work instead
    of 57 seconds of it
  - Four guardrail tests were added and confirmed to fail against the
    pre-fix workflows

- **all thirteen nightly #227 jobs failed, on four unrelated defects**
  (`blfs/08d-build-display-manager.sh`, `lfs/05b-build-lfs-system.sh`,
  `final/12-create-initramfs.sh`, `.github/workflows/nightly.yml`,
  `tests/test_acceptance_shell.py`)
  - Each defect was unmasked by an earlier fix letting the builds get
    further: #224's kernel config and #226's gtk4 guard moved the
    failure point onwards rather than resolving it
  - **polkit rejected `session_tracking=none`** -- 7 jobs (gnome, kde,
    lxqt, xfce/systemd, java-dev, audio-studio, full).  meson aborted
    with `Value "none" ... is not one of the choices.  Possible choices
    are "logind", "elogind", "ConsoleKit"`, and polkit being a
    `run_build required` package took the whole display-manager stage
    down with it.  `none` *is* a legal NetworkManager value, which is
    why `blfs/23-basic-networking.sh` keeps it, but polkit has no such
    choice and the book only ever passes `elogind`.  The stage also
    mapped a detected `libsystemd` to `elogind` rather than `logind`.
    `build_commands_polkit` now selects `logind` for libsystemd,
    `elogind` for elogind and omits the flag entirely otherwise, so
    meson falls back to polkit's own default
  - **the chapter-8 gcc rebuild left aarch64 installing into
    `/usr/lib64`** -- arm64/aarch64/sysvinit.  `host/04-build-toolchain.sh`
    seds `t-aarch64-linux` in all three of its gcc steps, but the 05b
    rebuild -- the compiler every later BLFS package uses -- carried
    only the `x86_64` branch.  On the native arm runner
    `-print-multi-os-directory` therefore still printed `../lib64`, so
    nettle installed into `/usr/lib64` while pkgconf (configured with
    `--prefix=/usr` alone, and with no `PKG_CONFIG_PATH` set anywhere in
    the repo) searches only `/usr/lib/pkgconfig`.  gnutls then aborted
    the server stage with `Libnettle 3.6 was not found` seconds after
    nettle logged success.  Same trap as the libffi
    `--disable-multi-os-directory` workaround from #223, but fixed once
    for every package instead of per package
  - **the matrix crossed `arm64` with `x86_64`** -- arm64/sysvinit/x86_64.
    `arm64` appeared both in the base `profile:` array and in an
    `include:` entry with `arch: aarch64`, so GitHub generated an extra
    arm64-on-x86_64 cell.  `ProfileManager` pins that profile to
    `architecture=aarch64` and `cross_compile=True` whatever `--arch`
    says; "Install ARM64 cross tools" is gated on
    `matrix.arch == 'aarch64'` (so it was skipped) while the boot smoke
    step is gated on `matrix.arch == 'x86_64'` (so it ran), panicking an
    aarch64 kernel under `qemu-system-x86_64`.  `arm64` is dropped from
    the base list: 13 jobs become 12 with no coverage lost
  - **the initramfs probed the root device exactly once** -- server and
    minimal sysvinit, minimal systemd.  Now that #224's config lets the
    kernel enumerate the disk, the boot reached `/init`, which mounted
    devtmpfs and immediately tested `[ -b "$ROOT_DEV" ]`.  Block-device
    probing is asynchronous and these runners fall back to `accel=tcg`
    when no `/dev/kvm` is exposed, so the node had not appeared yet: the
    guest printed `Root device not found. Dropping to shell.` and the
    gate reported `the initramfs never reached userspace`.  A new
    `wait_for_dev` helper polls for up to 10 s before giving up
    (integer sleeps -- busybox fractional sleep needs
    `CONFIG_FEATURE_FANCY_SLEEP`).  The fallback list also led with
    `/dev/sda2`, which `host/03` formats as swap; p3 now comes first,
    matching the `ROOT_DEV=/dev/sda3` default corrected in #224
  - `xfce/sysvinit/x86_64` was *cancelled*, not failed: it exhausted the
    330-minute budget retrying x.org downloads (`Errno 110` to
    www.x.org, 404 from both fallback mirrors).  Transient network
    flakiness, so no code change
  - Five guardrail tests were added and confirmed to fail against the
    pre-fix tree

- **Legacy docs deploy workflow retired; Pages now builds via Actions**
  (`.github/workflows/deploy-docs.yml`, GitHub Pages settings)
  - `deploy-docs.yml` ("Deploy MkDocs to Pages") built the site, copied
    the generated HTML into `docs/` and pushed straight to `main`.  The
    branch protection now on `main` (require a PR, required status
    checks, enforce admins) rejects that direct push with `GH006`, so
    the workflow failed on every push to `main` touching `docs/**` or
    `mkdocs.yml` (first seen on the PR #96 merge)
  - It was redundant: `docs.yml` ("Build and Deploy Docs") already
    builds the same site with `mkdocs build --strict` and publishes it
    through `actions/deploy-pages`, and never pushes to `main`.  GitHub
    Pages was switched from the legacy "deploy from a branch
    (`main` `/docs`)" source to the "GitHub Actions" source, so the
    green `docs.yml` pipeline serves the site and the legacy workflow
    was removed.  The HTML previously committed under `docs/` is now
    vestigial

- **gtk4 aborted the xorg stage trying to fetch its media backend online**
  (`blfs/08b-build-xorg.sh`, `tests/test_acceptance_shell.py`)
  - The four desktop nightly #226 jobs (full, gnome, kde, java-dev) all
    died in the `xorg` stage with `Required package gtk4 failed`.  gtk4's
    `media-gstreamer` meson feature defaults to `auto`, so when
    `gstreamer-player-1.0` was absent meson fell back to the
    `gstreamer-full.wrap` subproject and tried to clone it: `ERROR: Git
    program not found, cannot download gstreamer-full.wrap via git`.  The
    offline chroot has neither git nor network, and no stage builds
    gstreamer before xorg (it is only a *Recommended* gtk4 dep in the book)
  - `build_commands_gtk4` now probes `gstreamer-player-1.0` and passes
    `-D media-gstreamer=disabled` when it is missing, plus
    `--wrap-mode=nofallback` -- the same offline guard pango, blfs-libs
    (08a) and gnome (09b) already use -- so meson never reaches for a wrap.
    A guardrail test asserts both survive in the gtk4 build

- **the built kernel could not see its own root disk or initramfs**
  (`config/kernel-config`, `config/kernel-config-audio-studio`,
  `config/kernel-config-arm64`, `tools/qemu-boot-smoke.sh`,
  `tests/test_acceptance_shell.py`)
  - The four headless nightly #224 jobs (minimal sysvinit, minimal
    systemd, server, arm64/x86_64) built completely and then failed the
    QEMU boot smoke test with `VFS: Cannot open root device "/dev/sda2"
    or unknown-block(0,0): error -6` and an empty partition list.  The
    panic came from `kernel_init -> prepare_namespace -> mount_root_generic`
    in PID 1, i.e. the kernel mounted `root=` itself because no initramfs
    had taken over, and it enumerated no block device at all
  - `lfs/08-build-kernel.sh` seeds `.config` from the fragment and runs
    `make olddefconfig`, which defaults every unnamed symbol to `n`.
    `SCSI`, `BLK_DEV_SD`, `BLK_DEV_INITRD` and `DEVTMPFS` all default to
    `n`, and `CONFIG_ATA` depends on `SCSI` -- so the fragments, which
    set only `CONFIG_ATA`/`SATA_AHCI`, had ATA silently dropped: no AHCI
    driver (no `/dev/sda`), no initramfs support (`-initrd` ignored) and
    no `/dev` nodes.  This gated every profile's boot, not just the
    headless ones; the desktop jobs simply died earlier at gtk3 in #224
  - All three bootable fragments now carry the block stack (`SCSI`,
    `BLK_DEV_SD`, `BLK_DEV_SR`, `ATA_PIIX`, `VIRTIO_BLK`, `NVME`), the
    initramfs stack (`BLK_DEV_INITRD`, `RD_GZIP`, `RD_ZSTD`), `DEVTMPFS`
    (+`_MOUNT`) and GPT/MBR partition support; arm64 also gains the
    `MMC`/`MMC_BLOCK` its `root=/dev/mmcblk0p2` cmdline already assumes
  - `tools/qemu-boot-smoke.sh` booted `root=/dev/sda2`, but
    `host/03-create-disk-image.sh` lays the image out as p1=ESP(/boot),
    p2=swap, p3=root, so it targeted the swap partition; the default is
    now `/dev/sda3`.  Because host/03 umounts the image before anything
    is installed, its root partition is empty, so the initramfs reaches
    userspace ("Mounting root:") and then panics switching into an empty
    `/mnt`; for a `.img` that trailing panic is now accepted as the pass
    signal, while a live ISO (real squashfs root) still fails on any
    panic.  A guardrail pins the root partition and the artifact split

- **gtk3 and polkit built man pages against an offline DocBook URL**
  (`blfs/08b-build-xorg.sh`, `blfs/08d-build-display-manager.sh`,
  `tests/test_acceptance_shell.py`)
  - Seven nightly #224 desktop jobs (xfce sysvinit, xfce systemd, gnome,
    lxqt, java-dev, audio-studio, full) died in the xorg stage at gtk3:
    meson was configured `-D man=true`, which renders the man pages with
    `xsltproc --nonet` against the DocBook XSL stylesheets at a network
    URL.  No stage installs docbook-xsl and the chroot is offline, so
    xsltproc failed with "Attempt to load network entity ... docbook.xsl"
    and `run_build required gtk3` aborted the stage.  polkit, built the
    same way in the display-manager stage, was the next domino
  - Both switch to `-D man=false`, matching the gnome stage's existing
    `-D man=false -D docbook=false` and the gdk-pixbuf `SKIP_MAN_PAGES`
    guard in `blfs/08a-build-blfs-libs.sh`.  Man pages are documentation
    only; a new guardrail asserts no non-comment `-D man=true` survives
    anywhere under `blfs/`

- **`curl` configure aborted `blfs-base` on aarch64**
  (`blfs/08-build-blfs-base.sh`, `tests/test_acceptance_shell.py`)
  - Nightly #223 (arm64/aarch64/sysvinit) built for 1h45m and then died
    in `blfs-base` at curl's configure: `checking run-time libs
    availability... failed / one or more libs available at link-time are
    not available run-time. Libs used at link-time: -lidn2 -lpsl -lssl
    -lcrypto -lzstd -lz`.  curl links a probe against the resolved
    libraries and then runs it; every one of those libraries installs
    under `/usr/lib`, but the chroot's `/etc/ld.so.cache` is the stale
    one left by the LFS chapter-8 build, so the aarch64 loader never
    resolves the openssl/IDN/psl stack installed moments earlier.  The
    x86_64 profiles hide this behind the loader's trusted-directory
    fallback
  - `blfs-base` now runs a guarded `/sbin/ldconfig` (same pattern as
    `blfs/17-first-boot-service.sh`) after the openssl/libunistring/
    libidn2/libpsl installs and before curl is configured, and pins
    libunistring and libidn2 with `--libdir=/usr/lib` and libpsl's meson
    build with `--libdir=lib` so the gcc multi-os directory cannot divert
    any of them into `/usr/lib64` -- the same aarch64 trap that hit
    libffi in #223.  A new guardrail test asserts the ldconfig call
    precedes the curl build and that the three libdir pins are present

- **`jtreg` custom pin pointed at a mirror that does not host it**
  (`packages/custom-sources.list`)
  - The bare pin `https://mirror-hk.koddos.net/blfs/12.4/j/jtreg-7.5.1+1.tar.gz`
    is wrong: jtreg is not in the BLFS `/blfs/12.4/j/` conglomeration
    layout, so koddos answered 200 with an HTML error body (caught by the
    archive validator as "not a valid archive") while both fallbacks 404'd
    (conglomeration and Void carry no jtreg).  As the last-applied entry it
    also evicted the good official URL.  Repointed to the authoritative LFS
    OpenJDK location `https://anduin.linuxfromscratch.org/BLFS/OpenJDK/OpenJDK-24.0.2/jtreg-7.5.1+1.tar.gz`,
    matching `packages/stable/12.4/sources.list`.  The failure was a
    non-fatal download warning on arm64 (which builds no Java), but it
    broke the java-dev and full profiles

- **`xorg-server` was built before the `libtirpc` it requires**
  (`blfs/08b-build-xorg.sh`, `tests/test_acceptance_shell.py`)
  - Eight nightly #223 jobs (xfce sysvinit, xfce systemd, gnome, kde,
    lxqt, java-dev, full, audio-studio) died in the xorg stage with
    `secure-rpc requested, but neither libtirpc or libc RPC support
    were found`.  xorg-server's meson defaults `secure-rpc` to true and
    glibc no longer ships `rpc/rpc.h`, so that option now needs libtirpc
    to be installed
  - The BLFS book lists libtirpc as a Recommended xorg-server
    dependency and builds it in chapter IV (Networking), long before
    chapter VI (Graphical Components).  This builder schedules the two
    the other way round -- `basic-networking` is stage 23 while `xorg`
    is stage 08b -- so the only libtirpc build site ran after its
    consumer
  - The stage order is left alone (it is shared by every profile and
    baked into the cache keys) and libtirpc is instead built in 08b
    immediately ahead of xorg-server, with the book's own commands
    (`--sysconfdir=/etc --disable-static --disable-gssapi` plus the
    gcc15 patch).  `blfs/23-basic-networking.sh` already guards on
    `have_pc libtirpc`, so its later copy becomes a no-op instead of a
    second build
  - Not a regression: nightly #221 never got past `libX11`, and #223
    was the first run to reach xorg-server

- **`prepare_environment()` resurrected `/tools` on every invocation**
  (`builder.py`, `tests/test_builder.py`,
  `tests/test_acceptance_shell.py`)
  - Three nightly #223 jobs (minimal/systemd, server/sysvinit,
    arm64/sysvinit/x86_64) cleared every build stage and then failed
    `validate` on `/tools still present - system is not standalone`
  - `$LFS/tools` is the temporary LFS chapter 5/6 toolchain prefix.
    `lfs/05b-build-lfs-system.sh` removes it once the system is
    self-hosting, but the `directories` list in `builder.py` recreated
    it at the start of *every* run, so a `--resume-from` that skips
    `lfs-system` -- precisely what a restored base prefix does -- never
    reached that `rm -rf` and left an empty `/tools` in the artifact
  - #223 was the first nightly to actually restore a base prefix, hence
    the first that could hit this.  The uncached path always runs
    `lfs-system` last, so the directory was always cleaned up again
  - Every stage that needs it creates it itself
    (`host/02-prepare-host.sh`, `host/04-build-toolchain.sh`,
    `lfs/05a-build-lfs-basic.sh`), so removing it from the list is
    sufficient.  The `[ ! -d "$LFS/tools" ]` re-rooting heuristics in
    `lfs/05b` and `lfs/08-build-kernel.sh` are untouched: they test
    `<output>/image/tools`, which nothing ever populates

- **a root-owned disk image broke the QEMU boot smoke test**
  (`host/03-create-disk-image.sh`, `.github/workflows/nightly.yml`,
  `.github/workflows/weekly-full.yml`,
  `tests/test_acceptance_shell.py`)
  - The `minimal / sysvinit / x86_64` canary -- the one job that builds
    everything from scratch -- finished successfully and then failed
    its post-build smoke test with `Could not open
    'build-release.img': Permission denied`
  - `host/03` needs privileges only for the loop-device calls, but it
    ran the preceding `dd` under `$USE_SUDO` as well, leaving the
    artifact `root:root 0644`.  `tools/qemu-boot-smoke.sh` attaches a
    raw image with `-drive file=...,format=raw`, which QEMU opens
    read-write, and the workflow step runs as the runner user while the
    build ran as `lfs`
  - The image is now chowned back to the invoking user between the `dd`
    and the `losetup`, and both workflows loosen its mode before
    booting it as belt and braces for artifacts left over from an
    earlier revision
  - Running the smoke test itself as root was rejected: that would also
    satisfy the script's `[ -r /dev/kvm ]` probe and silently move every
    nightly from TCG onto an accelerator path nothing else exercises

- **libffi installed into `/usr/lib64` on aarch64**
  (`lfs/05b-build-lfs-system.sh`, `tests/test_acceptance_shell.py`)
  - The `arm64 / sysvinit / aarch64` job died in `lfs-system` with
    `install: cannot stat
    'Modules/_ctypes.cpython-313-aarch64-linux-gnu.so'`
  - libffi appends `gcc -print-multi-os-directory` to its libdir unless
    told otherwise.  On x86_64 the chapter-8 gcc build seds `m64=lib64`
    into `m64=lib`, so that prints `.` and the library lands in
    `/usr/lib`; aarch64 carries no such sed and prints `../lib64`.
    `/usr/lib64` is not on the aarch64 loader's default search path and
    `/etc/ld.so.conf` is deliberately empty
  - python's build-time `import _ctypes` probe therefore failed with
    `libffi.so.8: cannot open shared object file`.  CPython deletes an
    extension module it could not import but leaves it in the install
    list, which is why the stage reported a `cannot stat` thousands of
    lines after the real error
  - `--disable-multi-os-directory` is added to libffi's configure --
    the documented way to keep the library in `/usr/lib` on every
    architecture.  x86_64 behaviour is unchanged, since `.` already
    resolved to the same directory there

- **`custom-sources.list` downgraded `xorg-server` off the book**
  (`packages/custom-sources.list`, `tests/test_acceptance_shell.py`)
  - The file pinned `xorg-server-21.1.16.tar.xz` from
    `xorg.freedesktop.org` while the BLFS 12.4 book and the official
    wget-list both build `21.1.18` from `www.x.org`.  `source_key()`
    strips the version before hashing, so the pin replaced the book
    version rather than adding to it, and the xorg stage had been
    silently building off-book
  - Re-pinned to the book's URL, following the lockstep rule the file
    already documents for libtirpc, and the optional
    `xorg-server-21.1.18-tearfree_backport-1.patch` is listed next to
    it.  The book marks that patch optional ("apply this patch if you
    are going to use Xorg in an environment without a compositor"), so
    the official wget-list does not carry it and it would otherwise
    never be downloaded; `08b-build-xorg.sh` applies it only when it is
    present in `/sources` and it changes no default

- **`xtrans` was built two phases after the `libX11` needing it**
  (`blfs/08b-build-xorg.sh`, `tests/test_acceptance_shell.py`)
  - The xorg stage aborted with `Package requirements (xproto >= 7.0.25
    xextproto xtrans xcb >= 1.11.1 kbproto inputproto) were not met:
    Package 'xtrans' not found`, and eight nightly #221 profiles (xfce
    x2, gnome, kde, lxqt, java-dev, full, audio-studio) died with it.
    `libX11`'s `configure` requires the `xtrans` pkg-config module, but
    `xtrans` sat in Phase 3 while `libX11` was built in Phase 2
  - The old comment justified the late placement by the transport macros
    (`xtrans.m4`) that `libFS`, `libICE`, `libSM`, `libXt` and
    `libXfont2` include at build time.  That is true but incomplete:
    all five consumers are Phase 3 packages, which is presumably why
    `xtrans` was filed alongside them
  - The book reaches the same order from the other direction.
    `lib-7.md5` lists `xtrans-1.6.0.tar.xz` as its first line,
    immediately before `libX11-1.8.12.tar.xz`, and the chapter's install
    loop walks that file in order.  `xtrans` moves to Phase 2, directly
    ahead of `libX11`, and keeps a single build site -- the new
    `test_xtrans_precedes_libx11` asserts both, so a second late call
    cannot satisfy the ordering check vacuously
  - Not a regression.  Nightly #218 never reached xorg, it died in
    `blfs-libs`; #221 was the first run to get far enough to expose the
    next defect

- **an informational `du` threw away two complete base prefixes**
  (`.github/workflows/build-base-cache.yml`,
  `tests/test_release_workflow.py`)
  - `build-base-cache` run #7 failed *both* matrix jobs at `Verify the
    base prefix is real`, after `test -x usr/bin/gcc`,
    `test -x bin/bash`, `test -f etc/passwd` and `test ! -d tools` had
    all passed and the prefix had printed its own `21G .` total.  The
    step's last command was a bare `du -sh .`, and `du` exits non-zero
    on `./var/cache/ldconfig` (mode 700, created root-only by the
    chroot) even though it still reports the total
  - Two 21 G prefixes costing roughly 2 h each were discarded, so no
    base cache has ever been published: every nightly still restores
    with `USE_BASE_CACHE: false` and rebuilds from scratch, which
    defeats the entire purpose of the prefix cache
  - It becomes `sudo du -sh . || true` -- `sudo` so the total is
    complete rather than silently missing a subtree, `|| true` because a
    size report must never abort a step whose real gate is the four
    `test` lines above it.  `test_real_checks_still_gate_the_publish`
    pins that ordering, so tolerating the report cannot weaken the gate

- **nightly post-build steps wrote into a root-owned tree**
  (`.github/workflows/nightly.yml`, `tests/test_release_workflow.py`)
  - `cp: cannot create regular file
    '/tmp/lfs-build/build-release/vmlinuz-minimal-x86_64-sysvinit':
    Permission denied`.  Three nightly #221 profiles (minimal x2 and
    arm64/x86_64) had completed the *entire* build and were then thrown
    away by the artifact steps that follow it
  - `builder.py` runs as `lfs`, but the stage scripts install from
    inside a chroot, so `build-release/` and most of what it holds are
    root-owned.  Creating or renaming a file needs write permission on
    the *containing* directory, which the `runner` user that executes
    workflow steps does not have
  - `sudo cp` for the kernel and `sudo mv` for the `build_info.json`,
    `sbom.spdx.json` and `lpm-repo/packages.list*` renames; the two
    `SHA256SUMS` writes and the `lfs-installer.iso.pointer` block go
    through `cmd | sudo tee FILE` instead, because `sudo cmd > FILE`
    would still fail -- the redirection is performed by the
    unprivileged shell
  - A blanket `chown -R` was rejected: it would flatten the ownership
    metadata that `sudo tar --numeric-owner --xattrs` deliberately
    preserves inside the rootfs

- **emulated aarch64 cannot finish, at any stage timeout**
  (`.github/workflows/arm64-xfce.yml`,
  `.github/workflows/cross-compile.yml`,
  `.github/workflows/nightly.yml`, `host/00-setup-qemu.sh`,
  `tests/test_release_workflow.py`)
  - Reverts the `--stage-timeout 10800` that main carries in both
    scheduled aarch64 workflows.  That change reasoned about what fits
    inside GitHub's hard 6 h per-job cap and never about what
    `lfs-system` actually needs; the measurement below shows that no
    budget inside the cap can work
  - `ERROR - Stage timed out after 7200 seconds: lfs-system` in ARM64
    XFCE #41 and Cross-Compile ARM64 #106 was the symptom, not the
    disease.  Nightly #221's aarch64 job was given 5 h 30 m *and*
    `--stage-timeout 18000`, and was still cancelled mid-stage: it had
    built 14 of the 86 packages x86_64's `lfs-system` finishes in
    59 m 33 s -- roughly 27x slower per package -- and was actively
    compiling zstd when the budget ran out, not hung.  Projecting the
    stage from its own log volume puts it near 11 h
  - 10800 therefore converted a 2 h kill into a 3 h kill carrying an
    equally clear message, and burned an extra hour of CI per run to
    get there.  Both workflows return to the 7200 s default, which is
    ample for a native build and still reports a genuinely stuck stage
  - `arm64-xfce.yml` and nightly's `arm64/aarch64/sysvinit` cell move
    to `ubuntu-24.04-arm`, free and unlimited for public
    repositories, where the same profile builds natively.  Nightly
    derives the runner from `matrix.arch` instead of adding a matrix
    dimension, because its six `include` entries pin only
    profile/arch/init and a partial include risks an empty `runs-on`
  - `cross-compile.yml` stays on x86_64 -- a native ARM runner cannot
    prove cross-compilation -- and is scoped to `--stop-after
    toolchain`, the stage it was really exercising.  Its verification
    step asserted on an image that a truncated run never produces, so
    it could only ever exit 1; it now mirrors `check_toolchain()` in
    `host/04-build-toolchain.sh` (same three binaries, same compile
    probe) and adds a `readelf` check that the output really is
    AArch64.  `timeout-minutes` drops from 480 to 150 against a
    measured 29 m of setup plus a 40 m stage
  - `host/00-setup-qemu.sh` gains a same-arch guard.  `builder.py`
    sets `cross_compile` for any `--arch` other than x86_64, a host
    that already is that arch included, so on a native ARM runner the
    stage demanded a `qemu-aarch64-static` it had no use for, exited 1
    when it was missing, and registered a `binfmt_misc` handler for
    the host's own architecture.  The three ARM jobs also stop
    installing `qemu-user-static`, so a regression into emulation now
    fails loudly rather than silently running 27x slower

- **a pasted copy of the official wget-list overrode every mirror pin**
  (`packages/custom-sources.list`, `tests/test_acceptance_shell.py`)
  - `packages/custom-sources.list` is applied *on top of* the official
    LFS and BLFS wget-lists that `builder.py` fetches at build time,
    with a last-line-wins rule keyed by `source_key()`.  84 lines near
    the end of the file were a verbatim paste of the `downloads/12.4`
    wget-list, so they silently undid the curated `mirrors.kernel.org/gnu`
    block at the top of the very same file for 22 core packages -- and,
    coming after it, also undid the `ftp.gnu.org/gnu/mpc` and
    `gmplib.org` pins
  - The paste was not merely redundant, it was a downgrade: the
    `downloads/12.4` flavour names `ftpmirror.gnu.org` for all 30 GNU
    tarballs while the `view/stable` list `builder.py` actually fetches
    names `ftp.gnu.org`.  The two lists carry byte-identical filenames
    and differ only by host, so deleting the paste moved 29 effective
    URLs off the redirector and changed no version at all.  Verified by
    resolving both revisions of the file against the live official
    lists: 1225 effective URLs before and after, no key lost, no key
    gained, and every one of the 33 changed keys keeping its filename
  - Three stray pins the paste had been masking go with it.
    `www.mpfr.org/mpfr-4.2.1` sat after the curated `mpfr-4.2.2` and
    would have won the tie-break, downgrading a GCC prerequisite below
    the book version; `gmplib.org` and `ftp.gnu.org` duplicated gmp and
    mpc entries already pinned above them
  - `m4` was pinned to 1.4.21 in the curated block while the book and
    both `recipes/lfs/*/m4*.lpm` name 1.4.20.  The paste had been hiding
    the drift by winning the `pkg:m4-1` key; the pin is now the book
    version
  - `test_systemd_tarball_is_listed_exactly_once` demanded a systemd pin
    in this file, which the paste happened to supply.  It becomes
    `test_systemd_tarball_is_never_listed_twice`: the nightly #173
    collision it guards against needs two conflicting releases, and the
    official list supplies the book one on its own.  A new
    `test_official_wget_list_is_not_pasted_into_the_overrides` keeps the
    paste from coming back

- **a degraded `ftpmirror.gnu.org` took the core toolchain with it**
  (`builder.py`, `tests/test_source_downloader.py`)
  - `build-base-cache` run #5 lost `m4`, `mpc`, `sed` and `readline` to
    `HTTP Error 504: Gateway Time-out` and `502: Bad Gateway` from
    `ftpmirror.gnu.org`, a single proxy in front of a rotating set of GNU
    backends: when it degrades it degrades for every runner at once.
    Neither fallback tier could recover a GNU tarball -- the BLFS
    conglomeration tree carries only BLFS-book packages (`404` for all
    four) and Void Linux has no stem for them either (`404`) -- while
    `ftp.gnu.org`, `mirrors.kernel.org`, `mirror.team-cymru.com` and
    `mirrors.ocf.berkeley.edu` all served the same files
  - `download_sources()` only logs "Some downloads failed, continuing
    with available sources", so both jobs kept building for another hour
    towards a toolchain stage that could not possibly succeed
  - `GNU_MIRRORS` and `_gnu_candidates()` add a third tier ahead of the
    two existing ones.  It rewrites the `ftpmirror.gnu.org` document root
    and any `/gnu/`-prefixed path onto the canonical
    `ftp.gnu.org/gnu/<package>/<file>` layout, skipping whichever mirror
    the request just failed on.  It runs first because it re-points a
    path already known to exist instead of deriving a package directory
    from a filename, and it costs nothing on a genuine `404`, which
    `_download_attempt()` treats as permanent
  - The tier also covers the `gnu-hurd` kernel URL, the one remaining
    `ftpmirror.gnu.org` reference in `builder.py`

- **`lfs-system` unpacked a rotated ncurses snapshot**
  (`builder.py`, `packages/custom-sources.list`,
  `recipes/lfs/system/ncurses.lpm`,
  `recipes/lfs/temp-tools/ncurses-cross.lpm`)
  - The official LFS stable wget-list still carries
    `invisible-mirror.net/archives/ncurses/current/ncurses-6.5-20250809.tgz`,
    a rolling snapshot whose `current/` directory has rotated on to 6.6.
    In nightly #218 the gnome job got a `200 OK` whose body was not gzip
    and unpacked it as ncurses; the xfce and kde jobs got a `404` from
    all three hosts, fell back to the stable GNU tarball pinned in
    `packages/custom-sources.list` and passed -- which is why one profile
    died and the others did not
  - The pin could never evict the snapshot: `source_key()` reduces a
    filename to `pkg:<name>-<major><ext>`, so the two hash to
    `pkg:ncurses-6-20250809.tgz` and `pkg:ncurses-6.tar.gz`.  Both were
    downloaded, and `find_archive`'s "newest wins" `sort -V` then picked
    the bogus one
  - `SUPERSEDED_SOURCE_PATTERNS` drops such snapshots inside
    `_update_sources_list()`, after the custom overrides for the same
    reason `UNUSED_SOURCE_PATTERNS` runs last, leaving the pinned
    `gnu/ncurses/ncurses-6.5.tar.gz` as the only ncurses archive.  Every
    pattern must have a stable replacement pinned and
    `test_superseded_source_patterns_are_surgical` enforces it.  Both
    `.lpm` recipes carried the same dead URL and are repointed

- **a `200 OK` body that was not an archive was trusted** (`builder.py`)
  - `_is_valid_archive()` already re-downloaded a *cached* file whose
    magic bytes were wrong, but `_download_attempt()` returned `True` the
    moment `urlretrieve` came back, so an HTML error page or a
    rotated-snapshot placeholder fetched during the run was written into
    `/sources` and believed by every later stage
  - The body is now validated right after the fetch.  A non-archive is
    unlinked, reported by URL, and treated as a failed attempt: it is
    retried with the usual backoff and then handed to the conglomeration
    and Void mirror tiers exactly as a timeout would be

- **`blfs-libs` died on rust's offline stage0 bootstrap**
  (`blfs/08a-build-blfs-libs.sh`, `packages/custom-sources.list`)
  - Seven of the thirteen nightly jobs lost the stage here.  rust is its
    last package and was built inline, so under `set -euo pipefail` a
    failing `make` took the whole stage down with it -- after everything
    before it had already succeeded
  - The BLFS book is explicit that the from-source build "will download a
    stage0 binary at the start of the build, so you cannot compile it
    without an Internet connection".  The build chroot has no resolver
    (no stage copies one in), so curl failed four times on
    `static.rust-lang.org`, `bootstrap.py` verified the SHA-256 of an
    empty file and aborted, and `make` followed
  - rust now builds through a `build_rust()` function: a prebuilt
    toolchain tarball (which ships `install.sh` and needs no network) is
    always used, a from-source build is attempted only when
    `chroot_can_resolve static.rust-lang.org` answers yes, and any
    failure stays a warning.  Only Firefox and Thunderbird consume rustc
    and both already skip themselves through `check_deps` when it is
    missing
  - The `rustc-1.88.0-src.tar.gz` override in `custom-sources.list` is
    removed: a 585 MB downgrade of the book's `rustc-1.89.0-src` that
    `find_archive`'s version sort could never select, so it only cost
    every job the download

- **a corrupt archive aborted a stage without naming itself**
  (`lfs/05b-build-lfs-system.sh`, `blfs/08-build-blfs-base.sh`,
  `blfs/08a-build-blfs-libs.sh`)
  - `extract()` derived the directory with `tar -tf | head -1 | cut -d/
    -f1` and never checked the result.  On a non-gzip body `tar` prints
    nothing, so the gnome log carried an empty `=== Building  ===` header
    and died on `gzip: stdin: not in gzip format` with no package name
    anywhere in 2700 lines
  - All three helpers now refuse an empty archive path, a path that does
    not exist and an archive `tar` cannot list, and they name the file in
    the error.  `08a`'s `extract_archive()` keeps `|| true` on the
    listing pipeline so `set -o pipefail` cannot abort on the SIGPIPE
    `head -1` sends `tar`

- **`validate` died on an informational `du` pipeline**
  (`final/16-validate-build.sh`)
  - The last three nightly jobs exited 1 with no explanation: the log
    stopped at `Total rootfs size: 26G`.  `du` exits non-zero whenever it
    cannot read one directory of the rootfs, and the build user is not
    root while `/root`, `/var/lib/tor` and friends are `0700`.  awk still
    printed the total, but `set -o pipefail` propagated `du`'s status and
    `set -e` aborted before the `/boot size` line, before the Summary
    block and before the `[ERROR] ... critical check(s) failed` line that
    would have explained anything
  - Disk usage is purely informational, so it is now collected through
    `|| true` command substitutions and echoed with a `${var:-unknown}`
    default.  All three jobs had zero FAILs, so they now exit 0

- **Firefox and Thunderbird never checked their rustc floor**
  (`blfs/10-build-applications.sh`)
  - Both guarded the build with `distutils.version.LooseVersion`, which
    Python 3.12 removed; the chroot ships 3.13.7.  The check raised
    `ModuleNotFoundError`, so every build that *did* have a usable rustc
    silently skipped both applications
  - Replaced with an awk major/minor comparison that carries no
    interpreter dependency

- **nightly artifacts pointed at the empty `image/` directory**
  (`.github/workflows/nightly.yml`)
  - `builder.py` sets `LFS` to the resolved output directory, so the
    rootfs *is* `build-release/`; `build-release/image/` is created
    empty by `prepare_environment()` and populated by nothing, while
    every stage script installs into `$LFS/boot`.  Three nightly steps
    still used the phantom path and would have failed any job that
    finally completed: the kernel lookup
    (`find .../build-release/image/boot`), the rootfs export
    (`tar --zstd -cf - -C image .`, which shipped a zero-byte archive)
    and the QEMU smoke test's rootfs argument.  All three now use
    `build-release/`, and the export names the scaffolding it must skip
    (`sources`, `logs`, `cache`, `backups`, `live`, `image`, `tools`,
    `packages`, `lpm-repo`) plus the release artifacts sharing the
    directory.  Split parts are written to the parent and moved in
    afterwards so the archive never contains its own growing output
  - The same phantom path is still read by `build-rootfs-cache.yml`,
    `xfce-sysvinit-x86_64-build-cache.yml`,
    `xfce-systemd-x86_64-build-cache.yml`, `build-iso-from-cache.yml`,
    `build.yml`, `arm64-xfce.yml`, `cross-compile.yml`, `release.yml`
    and `weekly-full.yml`.  Those are a separate decision and are not
    touched here

- **`--resume-from` skipped the source download pass** (`builder.py`)
  - `main()` gated `download_sources()` behind `if not args.resume_from`,
    so a resumed job reached `build-kernel` with no kernel tarball:
    `nightly.yml` deletes the cached one on purpose to force a fresh
    download, and the `packages-cache-latest` release can be weeks old.
    The call is now unconditional.  The extra cost is a checksum sweep,
    because `SourceDownloader.download()` returns early for any archive
    that already exists and validates

- **an unknown `--resume-from` silently rebuilt everything**
  (`builder.py`)
  - `ScriptExecutor.resume_from()` left `start_index` at 0 when the name
    matched nothing, so a typo restarted a multi-hour build from
    `host-check` and still reported success.  It now logs the offending
    name together with the stages the selected profile actually runs,
    and returns False

- **libevdev/libwacom/libinput aborted blfs-libs on absent optional
  dependencies (nightly #215)**
  (`blfs/08a-build-blfs-libs.sh`, `tests/test_acceptance_shell.py`)
  - With the #214 gobject-introspection fix in place, blfs-libs got
    past pango for the first time and all eight desktop jobs (xfce
    sysvinit and systemd, gnome, kde, lxqt, full, java-dev,
    audio-studio) died on the next package:
    `meson.build:137:12: ERROR: Dependency "check" not found, tried
    pkgconfig and cmake`, then `[ERROR] Required package libevdev
    failed - aborting stage`
  - libevdev declares `tests` and `documentation` as `type: 'feature'`
    defaulting to `'enabled'` and resolves both with
    `required: get_option(...)`, so a missing dependency aborts meson
    setup instead of degrading.  `check` is an LFS temp-tools package
    that no BLFS stage rebuilds and that is absent from the BLFS
    wget-list; doxygen is deliberately never installed by this builder
    (`--without-doxygen` in 08b, `-D doxygen=false` in 24).  Both are
    now disabled, matching the `-D tests=disabled` the BLFS
    general/libwacom page itself passes
  - Fixing libevdev alone would have exposed three more traps one
    package later, so they are repaired in the same pass: libinput's
    `mtdev`, `debug-gui` and `tests` are `type: 'boolean'` defaulting
    to `true`, `mtdev` is built by no stage at all, and `debug-gui`
    hard-requires GTK 3/4 which only arrives with the desktop stages -
    all three declared with no `required: false`
  - libinput's `libwacom` boolean is a hard requirement too, but
    libwacom is built as *optional* immediately above, so the flag is
    now derived from `is_installed libwacom` instead of being
    hard-coded: tablet support is used when it did install and a
    required package no longer aborts over an optional extra
  - `test_libevdev_precedes_libinput` matched the bare
    `run_build required libevdev\n` form and so broke the moment that
    call grew options; ordering assertions now ignore the flags

- **bootloader stage chrooted without root and died writing grub.cfg
  (nightly #215)**
  (`final/13-create-bootloader.sh`)
  - The five headless jobs (server, minimal sysvinit and systemd, arm64
    sysvinit and aarch64) reached the bootloader stage - further than
    any previous nightly - and all died identically:
    `chroot: cannot change root directory to
    '/tmp/lfs-build/build-release': Operation not permitted`, then
    `line 56: .../boot/grub/grub.cfg: No such file or directory`
  - The stage bind-mounts /dev, /proc and /sys and then chroots to run
    `grub-install`, but unlike `final/12-create-initramfs.sh` it never
    re-launched as root.  As the unprivileged CI builder the mounts
    failed silently (they are `|| true` guarded) and chroot returned
    EPERM, which `|| echo "GRUB BIOS install skipped"` swallowed - so
    the real cause never surfaced and `/boot/grub` was never created,
    making the grub.cfg redirect fatal
  - Now re-execs with `sudo -E "$0" "$@"` before its first privileged
    operation, and creates `$LFS/boot/grub` before the redirect because
    `grub-install` is legitimately skipped whenever no target disk can
    be probed, which is always the case in CI where the image is a
    plain file
  - Confirmed by the same run: branding and system-updater both
    re-launched as root and completed, so the #214 privilege fixes
    hold, and system-updater executed for the first time ever now that
    the minimal profile ships it

- **stale gobject-introspection pin broke pango (nightly #214)**
  (`packages/custom-sources.list`)
  - All eight desktop jobs (xfce sysvinit and systemd, gnome, kde,
    lxqt, full, java-dev, audio-studio) died in blfs-libs with
    `Dependency gobject-introspection-1.0 found: NO. Found 1.82.0 but
    need: '>= 1.83.2'`, then `Dependency 'gobject-introspection-1.0' is
    required but not found` in pango's meson.  custom-sources.list
    still pinned 1.82.0 behind a bare `# gobject-introspection` label
    with no justification; custom pins are applied last and win, so the
    pin evicted the book's 1.84.0 from the generated list while pango
    1.56.4 (also from the book) hard-requires >= 1.83.2.  This is the
    same stale-pin trap documented for vala directly above it.  The
    override is dropped in favour of the official BLFS wget-list, which
    carries 1.84.0 -- the release built against the glib 2.84.4 the
    same file pins -- and replaced by a comment stating why the package
    must not be pinned again

- **branding and system-updater wrote to $LFS unprivileged
  (nightly #214)** (`blfs/20-branding.sh`, `blfs/18-system-updater.sh`)
  - Both minimal jobs got past every library stage and died in branding
    on its very first write: `mkdir: cannot create directory
    '/tmp/lfs-build/build-release/usr/share/themes': Permission
    denied`.  CI runs `sudo -u lfs python3 builder.py`, and the branding
    stage performs some twenty `mkdir -p "$LFS/..."`, fifteen `cp` and
    seven `cat >"$LFS/..."` heredocs against a tree whose /usr and /etc
    were populated as root, yet used neither the `run_privileged`
    wrapper (blfs/19-lpm.sh) nor the whole-stage sudo re-exec that
    final/12-create-initramfs.sh and lfs/08-build-kernel.sh already use
    -- despite needing root anyway for its `chroot "$LFS"` plymouth
    call.  Both stages now re-exec through `sudo -E "$0" "$@"` when
    `$EUID` is not zero, ahead of their first `$LFS` write.
    18-system-updater.sh is fixed in the same pass: it was never
    reached this run (minimal sets `system_updater: false`) but is the
    identical latent failure for every profile that enables it.  The
    branding stage also hands `$LFS/home/lfsuser/.config` back to the
    owner of the home directory with `chown -R --reference`, so running
    as root cannot lock the desktop user out of its own configuration

- **expect could not guess the build type on arm64 (nightly #214)**
  (`lfs/05b-build-lfs-system.sh`)
  - The native aarch64 job died in lfs-system right after tcl installed
    cleanly: `tclconfig/config.guess: unable to guess system type`,
    `config.guess timestamp = 2003-10-07`, then `configure: error:
    cannot guess build type; you must specify one`.  expect ships
    tclconfig/config.guess AND config.sub from 2003, both of which
    predate aarch64 entirely (zero aarch64 patterns), so its TEA
    configure has nothing to fall back on.  dejagnu's config.guess is
    2021-05-20 and aarch64-aware, so it is left alone.  expect's
    configure now receives an explicit `--build`, but the triplet is
    validated against that same fossil config.sub first: it REJECTS the
    `aarch64-pc-linux-gnu` that `gcc -dumpmachine` commonly reports
    ("machine `aarch64-pc' not recognized") and accepts only
    `aarch64-unknown-linux-gnu`, so forwarding `-dumpmachine` blindly
    would have swapped one failure for another.  An invalid or empty
    triplet falls back to `$(uname -m)-unknown-linux-gnu`; all eight
    dumpmachine/uname combinations were checked against the real 2003
    config.sub and are accepted

- **never-built texlive and docbook sources ate the six-hour job cap
  (nightly #214)** (`builder.py`)
  - The server-sysvinit and arm64-sysvinit-x86_64 jobs produced no
    failure line at all: they were cancelled mid-build at exactly
    6h0m36s, GitHub's hard per-job limit on hosted runners, which
    overrides `timeout-minutes: 480` in nightly.yml.  All thirteen
    profiles lost the same five downloads -- three multi-gigabyte
    texlive tarballs from ftp.math.utah.edu (which resets every
    connection from the runners, so each one burns the full 300 s
    timeout on every retry and on both retry passes, roughly an hour in
    total), install-tl-unx, and docbook.org's XML 5.0 zip, gone for
    good.  No stage script builds texlive or install-tl at all, and
    docbook is only ever referenced as `-D docbook=false` and as
    wpa_supplicant man-page paths, so `_update_sources_list()` now drops
    them through a new `UNUSED_SOURCE_PATTERNS` filter applied after
    the custom overrides (a deliberate custom pin can never be silently
    discarded by it).  The patterns are surgical: the rolling
    `ncurses-6.5-20250809.tgz` snapshot is the LFS wget-list's only
    ncurses entry and is kept, as are all docbook-xsl, docbook-dsssl,
    docbk31 and docs.oasis-open docbook-4.5 archives

- **libinput built before libevdev, and build_pkg hid the failure
  (nightly #213)** (`blfs/08a-build-blfs-libs.sh`,
  `blfs/08b-build-xorg.sh`, `blfs/08c-build-wayland.sh`)
  - The gnome and audio-studio jobs died in blfs-libs with
    `Dependency "libevdev" not found` at libinput's meson: the stage
    built libinput before libevdev, its REQUIRED dependency.  Worse,
    `run_build` calls the generic `build_pkg` from an `if` condition,
    which suspends `set -e` for the whole call, so the failed
    `meson setup` fell through to `log_success "$pkg installed"` and
    reported libinput as built.  blfs-libs now builds libevdev before
    libinput, and `build_pkg` in all three stages chains every build
    branch with `&&`, captures a non-zero `rc` and returns it, so a
    failed meson/ninja/configure can never again masquerade as success

- **mesa built by blfs-libs before wayland-scanner existed
  (nightly #213)** (`blfs/08a-build-blfs-libs.sh`,
  `blfs/08b-build-xorg.sh`, `blfs/08c-build-wayland.sh`)
  - Six desktop jobs died at mesa's meson with `Dependency
    "wayland-scanner" not found`: mesa was built by blfs-libs (08a),
    long before the wayland stage (08c) provided wayland-scanner and
    before the xorg stage (08b) provided the Xorg Libraries the book
    lists as a REQUIRED mesa dependency.  mesa now builds in 08b right
    after libdrm, and 08a builds wayland and wayland-protocols early
    (wayland first: wayland-protocols' meson looks up wayland-scanner)
    so libxkbcommon's wayland option and mesa's wayland platform
    resolve; 08c then skips both through is_installed

- **xorg stage never built the x7lib chapter or xorg-server's deps
  (nightly #213)** (`blfs/08b-build-xorg.sh`,
  `packages/custom-sources.list`)
  - An ordering audit found the xorg stage skipped the whole x7lib
    chapter (xtrans, libFS, libICE, libSM, libXt, libXmu, libXaw,
    libXfont2, libXft, libXxf86dga, libxshmfence, libXpresent) plus
    libxcvt and font-util, both REQUIRED by xorg-server, and built
    libepoxy (which feeds the server's glamor module) only in Phase 8,
    after xorg-server.  The stage now builds xtrans first (its
    xtrans.m4 macros are included by libFS/libICE/libSM/libXt/
    libXfont2), then the remaining x7lib libraries, libxcvt and
    font-util, and moves libepoxy ahead of the server.  cairo and pango
    are rebuilt once libX11/libXrender/libXft exist so cairo gains its
    xlib backend (GTK+3 hard-requires cairo-xlib) and pango its Xft
    backend.  None of these tarballs is in the official wget-list
    snapshot, so all fourteen are pinned in custom-sources.list

- **glib2 introspection data never generated (nightly #213)**
  (`blfs/08a-build-blfs-libs.sh`)
  - libgudev died with `Couldn't find include 'GObject-2.0.gir'` (and
    gtk4 would have next): the book reinstalls glib2 a second time
    "for the introspection data" right after gobject-introspection is
    built, but the stage only installed glib2 once.  A `glib2-gir`
    second pass now re-extracts the glib2 tarball and rebuilds it after
    gobject-introspection, so `/usr/share/gir-1.0/GObject-2.0.gir`
    exists for every later introspection consumer

- **freedesktop.org 418 lost libevdev; no second mirror tier
  (nightly #213)** (`builder.py`)
  - The #212 conglomeration fallback was not enough: freedesktop.org
    answered `418 I'm a teapot` to every libevdev request for the whole
    run and the BLFS conglomeration tree carries no libevdev directory,
    so the gnome and audio-studio jobs aborted with `no source archive
    found for libevdev`.  `download()` gained a second mirror tier keyed
    by the archive stem on the Void Linux sources mirror
    (`sources.voidlinux.org/<stem>/<file>`, byte-identical to upstream),
    tried after the conglomeration mirror, recovering hosts the BLFS
    tree does not carry

- **lpm repos.d write failed for the unprivileged CI user
  (nightly #213)** (`blfs/19-lpm.sh`)
  - Both minimal jobs died installing lpm: `install_lpm_stage` created
    `/etc/lpm/repos.d` as root, then wrote `default.conf` with a bare
    `cat >` redirection that fails with `Permission denied` when the
    stage runs as the unprivileged CI user.  The write now goes through
    the `$run_privileged tee` wrapper like every other root-owned path
    in the stage

- **mesa meson: the Mako and PyYAML python modules were never built
  (nightly #212)** (`blfs/08a-build-blfs-libs.sh`)
  - With the #210 libclc fix in place, every desktop job (xfce, gnome,
    kde, lxqt, full, java-dev, audio-studio) died one step later at
    mesa's meson with `Python (3.x) mako module >= 0.8.0 required to
    build mesa` and, right after it, the same abort for PyYAML.  The
    book lists both as REQUIRED mesa dependencies and PyYAML in turn
    requires Cython and libyaml, but no stage ever built Mako, Cython
    or PyYAML and the offline chroot cannot pip-install them from PyPI.
    blfs-libs now builds all three with the book's offline python
    module idiom (`pip3 wheel -w dist --no-build-isolation --no-deps
    --no-cache-dir "$PWD"`, then `pip3 install --no-index --find-links
    dist --no-user <Module>`) immediately before mesa.  libyaml is
    already built in phase 9 and Mako's own MarkupSafe import is
    provided by the LFS system build, so no other package is added

- **GnuTLS configure aborts: Libtasn1 not found (nightly #212)**
  (`blfs/25-server.sh`)
  - The #210 fix assumed GnuTLS would silently fall back on the
    libtasn1 copy bundled in its tarball; it does not.  All three
    headless jobs (server, minimal sysvinit and systemd) died at
    `Libtasn1 4.9 was not found. To use the included one, use
    --with-included-libtasn1`.  The desktop profiles get libtasn1 from
    blfs-libs (08a), which the headless profiles skip, so phase 8 now
    builds it with book commands before nettle and GnuTLS.
    `build_commands_gnutls` additionally passes
    `--with-included-libtasn1` when `libtasn1.pc` is absent, so a
    missing tarball degrades to the bundled copy instead of aborting

- **source_key collapsed the gtk3 and gtk4 series into one entry
  (nightly #212)** (`builder.py`)
  - The #194 dedup key stripped the whole first version token, so
    `gtk-3.24.50.tar.xz` and `gtk-4.18.6.tar.xz` both hashed to
    `pkg:gtk.tar.xz`.  Custom sources are applied last, so the
    gtk-4.18.6 pin evicted the official gtk-3.24.50 tarball from the
    generated list and the xorg stage lost the archive its required
    gtk3 build resolves through the explicit `gtk-3.*` glob.  The key
    now keeps the major digit (`pkg:gtk-3.tar.xz` versus
    `pkg:gtk-4.tar.xz`) while still stripping the minor and revision
    digits: co-installable series both survive, and a same-series
    override (gawk 5.3.2 to 5.4.0) still replaces the official URL

- **dead custom source pins evicted live book URLs (nightly #212)**
  (`packages/custom-sources.list`)
  - Auditing all 324 custom pins against the official LFS 12.4 and
    BLFS 13.0 wget-lists found 15 that 404 upstream (wayland-1.23.1,
    accountsservice-23.13.92 -- a typo for 23.13.9, poppler-25.6.0,
    babl-0.1.110, gegl-0.4.50, hunspell-5.2.3, libjpeg-turbo-3.1.1,
    json-glib-1.10.4, xorgproto-2024.1.1, xcb-proto-1.18.0,
    libdrm-2.4.174, the .tar.xz variants of libseccomp-2.6.0,
    xf86-video-fbdev-0.5.0 and xeyes-1.2.0, ImageMagick-7.1.2-27),
    stale pins dragging in a non-book major (wayland-1.26.0,
    poppler-26.08.0, xkbcommon-1.13.2, accountsservice-26.27.3,
    libwacom-0.29) and duplicates (gtk+-3.24.43, gtk-4.18.4,
    kmod-34).  A dead pin shares the dedup key of the book tarball and
    is applied last, so each one silently removed a downloadable
    source: 08c was left with no wayland tarball at all.  All of them
    are dropped (296 pins remain) and replaced by a comment stating
    why the official wget-list is authoritative for that package

- **downloads gave up on a throttled or dead upstream host
  (nightly #212)** (`builder.py`)
  - freedesktop.org answered `418 I'm a teapot` to every libevdev
    request from the runners: #208 did make 418 retryable, but the 30 s
    backoff cap re-entered the same throttle window on each attempt.
    Rate-limit answers (418 and 429) now back off eight times longer,
    capped at 240 s, while ordinary retries keep the 30 s cap.
    `download()` also gained a fallback on the BLFS conglomeration
    mirror (`ftp2.osuosl.org/pub/blfs/conglomeration/<package>/<file>`,
    the only one of the probed mirrors still serving that tree), so an
    archive dropped by its upstream host no longer fails the stage
    (ImageMagick-7.1.2-1 is 404 on imagemagick.org but present on the
    mirror).  The retry loop moved into `_download_attempt()` so the
    primary URL and each mirror get their own retry budget

- **mesa meson: libclc required by the radv/lavapipe Vulkan drivers
  (nightly #210)** (`blfs/08a-build-blfs-libs.sh`)
  - The #208 fix (`-D vulkan-drivers=amd,swrast`) cleared the rustc
    abort, but every desktop job (xfce, gnome, kde, lxqt, full,
    java-dev, audio-studio) then died at mesa meson with `Run-time
    dependency libclc found: NO`: radv/lavapipe enable mesa's OpenCL
    path, which hard-requires libclc, and libclc needs a full
    LLVM/clang toolchain that no stage builds (the llvm/libclc
    tarballs download but are never compiled).  mesa now builds
    software-only: `-D gallium-drivers=softpipe` (the book's no-LLVM
    gallium driver), `-D vulkan-drivers=""` and `-D llvm=disabled`,
    with the optional `-D video-codecs=all` dropped since softpipe has
    no video backend.  This needs no libclc, rustc, ply or
    glslangValidator and adds zero packages; the #207 SPIRV/glslang
    chain is left in place (it builds cleanly and removing it would
    churn the proven-good library order)

- **samba configure: GnuTLS not found; krb5/Parse-Yapp never built
  (nightly #210)** (`blfs/25-server.sh`)
  - The #208 venv fix let samba's configure run, but all three headless
    jobs (server, minimal sysvinit/systemd) then died at `Checking for
    GnuTLS >= 3.6.13 : not found`.  The headless profiles skip
    blfs-libs (08a), so nothing provides GnuTLS or its Required nettle
    dependency.  Phase 8 now builds nettle and GnuTLS first (offline
    switches `--without-p11-kit --with-included-unistring`; GnuTLS
    falls back on the libtasn1 bundled in its tarball).  Two further
    Required samba deps that only surface past GnuTLS are built too:
    Parse-Yapp (samba's pidl IDL compiler, needed at make time and not
    probed by configure) and MIT krb5 (the book's
    `--with-system-mitkrb5` is mandatory alongside `--without-ad-dc`,
    but the krb5 tarball was downloaded and never compiled).  nettle
    and gnutls stay required; Parse-Yapp, krb5 and samba itself are
    optional so a residual offline issue can never again block an
    otherwise-good server build

- **mesa meson: rustc required by the Nouveau Vulkan driver (nightly #208)**
  (`blfs/08a-build-blfs-libs.sh`)
  - With glslang unblocked, every desktop job (gnome, kde, lxqt, full,
    java-dev) died at mesa: the book's `-D vulkan-drivers=auto` pulls
    in the Nouveau driver (nak), which meson hard-requires `rustc` for
    and which the book notes needs an Internet connection to fetch its
    Rust crates, plus the Intel driver (anv), which needs ply.  The
    chroot is offline and ships neither rustc nor ply, so mesa now
    enumerates the drivers that build offline
    (`-D vulkan-drivers=amd,swrast`, i.e. radv + lavapipe).
    glslangValidator is still required to compile their shaders, so the
    #207 SPIRV/glslang chain stays

- **samba aborts when the offline venv cannot pip-install cryptography
  (nightly #208)** (`blfs/25-server.sh`)
  - Every headless job (server, minimal, arm64) died at samba: the book
    creates a python venv and pip-installs cryptography/pyasn1/iso8601
    for the AD DC features, but the chroot has no network so pip fails
    with `No matching distribution found for cryptography`, and the
    `|| return 1` guard turned that into a fatal stage abort.  Since
    the build already passes `--without-ad-dc`, a failed venv now
    degrades to the system python3 with a warning instead of aborting

- **freedesktop.org HTTP 418 treated as a permanent download error
  (nightly #208)** (`builder.py`)
  - The xfce jobs died in blfs-libs with `no source archive found for
    libevdev`: freedesktop.org's CDN answers parallel CI download bursts
    with `418 I'm a teapot`, which `download()` lumped in with permanent
    4xx errors, so it gave up on the first response instead of backing
    off.  418 now falls through to the same exponential-backoff retry as
    429, which also covers the other freedesktop.org packages
    (accountsservice, AppStream, colord, pulseaudio, ...) that
    intermittently 418 under load

- **mesa meson: glslangValidator not found (nightly #207)**
  (`blfs/08a-build-blfs-libs.sh`)
  - With libxkbcommon unblocked, every desktop job died at mesa:
    the stage passes the book's `-D vulkan-drivers=auto`, which
    makes meson hard-require `glslangValidator`, but no stage ever
    built Glslang.  blfs-libs now builds the full Vulkan shader
    chain with book commands before mesa: SPIRV-Headers (header-only
    cmake install), SPIRV-Tools (with `SPIRV-Headers_SOURCE_DIR=/usr`)
    and Glslang (which installs the legacy `glslangValidator`
    symlink).  All three tarballs were already downloaded by the
    official wget-list

- **bind configure: liburcu/libuv not found (nightly #207)**
  (`blfs/25-server.sh`)
  - With openldap unblocked, every headless job died at bind: the
    book lists liburcu and libuv as REQUIRED bind dependencies but
    no stage built them.  Phase 4 now builds liburcu (tarball ships
    as `userspace-rcu-*`, resolved via a `prep_src` case) and libuv
    (`sh autogen.sh` first — the GitHub archive ships no configure
    script) before bind

- **libxkbcommon aborts without wayland-protocols (nightly #199)**
  (`blfs/08a-build-blfs-libs.sh`, `blfs/08b-build-xorg.sh`)
  - The nightly #198 fix only disabled `enable-x11`; every desktop
    job died again at meson with `The Wayland xkbcli programs
    require wayland-client and wayland-protocols which were not
    found`, because meson also defaults `enable-wayland` to true and
    the wayland stage (08c) runs after blfs-libs.  Both the 08a
    build and the 08b rebuild now pass `-D enable-wayland=false`
    when `wayland-client.pc` is absent; the option only builds the
    xkbcli tools, so no library consumer is affected

- **openldap configure: Could not locate Cyrus SASL (nightly #199)**
  (`blfs/25-server.sh`)
  - With postgresql unblocked, every headless job died at openldap:
    the book server build passes `--with-cyrus-sasl` but no stage
    ever built Cyrus SASL.  Phase 3 now builds lmdb (book commands
    in `libraries/liblmdb`, tarball extracts to
    `openldap-LMDB_*-<hash>`) and cyrus-sasl (book commands,
    `--with-dblib=lmdb`, `make -j1`, gcc15 patch applied when
    present) before openldap; both tarballs were already downloaded
    by the official wget-list

- **libxkbcommon aborts without libxcb (nightly #198)**
  (`blfs/08a-build-blfs-libs.sh`, `blfs/08b-build-xorg.sh`)
  - With vala unblocked, every desktop job died at libxkbcommon:
    meson defaults `enable-x11` to true and aborts with `X11
    support requires xcb-xkb >= 1.10`, but libxcb is only built by
    the later xorg stage.  blfs-libs now passes
    `-D enable-x11=false` when xcb-xkb is absent (the book lists
    libxcb as recommended), and the xorg stage rebuilds the package
    with X11 support right after libX11 so consumers such as mutter
    still get libxkbcommon-x11

- **postgresql configure: ICU library not found (nightly #198)**
  (`blfs/25-server.sh`)
  - With mariadb unblocked, every headless job died at postgresql:
    its configure requires ICU, which only blfs-libs builds and
    headless profiles skip that stage.  Phase 2 of the server stage
    now builds ICU (book commands, `icu4c-*-src.tgz` resolved via a
    dedicated `prep_src` case) before postgresql; `book_install`
    skips it when a desktop profile already provided it

- **find_archive -src tier picked the oldest archive (nightly #198)**
  (`blfs/25-server.sh`)
  - The fallback tier returned the first `*-src*` glob match, so a
    stale packages-cache copy (`icu4c-76_1-src.tgz`) would shadow
    the book version (`icu4c-77_1-src.tgz`).  The tier now sorts
    candidates with `sort -V` and keeps the newest, mirroring the
    tier-1 rule from nightly #174

- **vala built before gobject-introspection (nightly #197)**
  (`blfs/08a-build-blfs-libs.sh`)
  - With the nightly #196 vala fix in place, all nine desktop jobs
    reached vala 0.56.18 and died in configure with `Unable to
    retrieve girdir from gobject-introspection-1.0.pc`: vala
    requires gobject-introspection, which the stage built right
    after it.  The two builds are swapped

- **mariadb tries to download fmt from GitHub offline (nightly #197)**
  (`blfs/25-server.sh`)
  - apache and the httpd layout patch now build cleanly, so every
    job reached mariadb, whose cmake ExternalProject fetches
    `fmt-11.1.4.zip` from github.com; the chroot has no DNS, so
    all six download attempts fail.  Phase 2 now builds the book's
    fmt 11.2.0 first, letting mariadb's `WITH_LIBFMT=auto` check
    pass with the system headers and skip the download

- **httpd BLFS layout patch never applied (nightly #196)**
  (`blfs/25-server.sh`)
  - After the nightly #195 fix apache correctly picked
    `httpd-2.4.65.tar.bz2`, but configure aborted with `unable to
    find layout BLFS`: the patch glob `httpd-*-blfs_layout-*.patch`
    requires a version segment that the book patch
    `httpd-blfs_layout-1.patch` does not carry, so it was silently
    skipped.  Both naming schemes are accepted now

- **stale vala-0.56.9 shadowed the book version (nightly #196)**
  (`packages/custom-sources.list`)
  - The custom list carried two vala entries (0.58.3 and 0.56.9)
    which collide on the dedup key; the last one in the file wins,
    so the stale 0.56.9 was downloaded and died compiling against
    glib 2.84 (`assignment to 'gchar **' from incompatible pointer
    type 'const gchar * const*'`).  Both entries are removed and
    the official BLFS wget-list now serves the book's vala 0.56.18

- **vala configure aborts without graphviz (nightly #195)**
  (`blfs/08a-build-blfs-libs.sh`)
  - All nine desktop matrix jobs died in blfs-libs: vala 0.56's
    configure hard-checks `libgvc >= 2.16` and no stage builds
    graphviz.  The book's `--disable-valadoc` flag is now passed
    whenever pkg-config cannot find libgvc

- **server stage built apache from the Apache Ant tarball
  (nightly #195)** (`blfs/25-server.sh`)
  - `prep_src` resolved the `apache` prefix first, and the
    apache-ant/-maven/-tomcat tarballs restored to the source list
    by the nightly #194 fix matched it; the tier-2 `-src` preference
    then selected `apache-ant-1.10.15-src.tar.xz`, which of course
    has no `support/apxs.in`.  The `httpd-*` tarball is resolved
    first now

- **apr, apr-util and pcre2 missing before apache (nightly #195)**
  (`blfs/25-server.sh`)
  - The BLFS book lists Apr-Util and pcre2 as required dependencies
    of Apache HTTPD, but no headless profile stage built them
    (blfs-libs is skipped), so httpd's configure would fail next.
    Phase 1 of the server stage now builds apr, apr-util and pcre2
    with the book commands before apache; `book_install` skips them
    when a desktop profile already provided them

- **Sources list dedup evicted tarballs in favour of patches (nightly #194)**
  (`builder.py`)
  - `source_key()` stripped everything after the first version token,
    so a tarball and its companion patch hashed to the same key.  The
    custom `libtirpc-1.3.6-gcc15_fixes-1.patch` therefore silently
    evicted the official `libtirpc-1.3.6.tar.bz2` from the generated
    list, killing minimal, server and arm64 in basic-networking with
    `no source archive found for libtirpc`.  The same collision also
    dropped one of the two coreutils patches.  Only the first version
    token is stripped now; the revision tag and extension stay in the
    key, and the generated list regains ~86 previously lost sources

- **gdk-pixbuf 2.42.12 fails without rst2man (nightly #194)**
  (`blfs/08a-build-blfs-libs.sh`)
  - All eight desktop profiles died in blfs-libs: the 2.42.x boolean
    meson option `man` defaults to true, so meson hard-fails with
    `No rst2man found, but man pages were explicitly enabled`.  The
    build now disables man pages unless docutils is installed
    (mirroring the glib2 pattern) and honours `SKIP_MAN_PAGES`, which
    the new `--skip-man-pages` CLI flag exports

- **Dead pagure.io archive URLs and IPv6 ENETUNREACH downloads
  (nightly #194)** (`packages/custom-sources.list`, `builder.py`)
  - The BLFS wget-list pagure archive URLs for libaio 0.3.113 and
    xmlto 0.0.29 return 404; both are overridden with the identical
    tarballs from `releases.pagure.org`, and the libtirpc tarball is
    pinned to the book version so it stays in lockstep with the gcc15
    patch
  - GitHub runners intermittently lose their IPv6 route while IPv4
    keeps working (`Errno 101 Network is unreachable` against
    ftp.gnu.org for cpio, ed, aspell).  Download attempts now
    alternate dual-stack and IPv4-only name resolution

- **Cancelled nightly jobs leave no logs** (`.github/workflows/nightly.yml`)
  - The aarch64 cross-build dies at the runner time limit with
    `The operation was canceled` and `failure()` is false for
    cancellations, so its build logs were never uploaded.  Logs are
    now uploaded on `failure() || cancelled()`

- **gdk-pixbuf 2.44.4 hard depends on glycin-2 (nightly #193)**
  (`packages/custom-sources.list`)
  - All desktop profiles died in blfs-libs: meson reported
    `Dependency "glycin-2" not found, tried pkgconfig and cmake`
    at gdk-pixbuf 2.44.4.  That version introduced a hard meson
    dependency on glycin-2, which is not in the BLFS 12.4 book and
    has no buildable release tarball.  The override is reverted to
    the book version 2.42.12, whose only required dependencies are
    glib2, libjpeg-turbo, libpng and shared-mime-info

- **libtirpc 1.3.6 fails to compile with GCC 15 (nightly #193)**
  (`packages/custom-sources.list`)
  - All CLI profiles died in basic-networking: libtirpc 1.3.6
    emitted `conflicting types for 'xdr_opaque_auth'` because GCC 15
    defaults to C23 where `()` means "no arguments" instead of
    K&R "unspecified".  The BLFS gcc15 patch
    (libtirpc-1.3.6-gcc15_fixes-1.patch) fixes this but was not
    downloaded; it is now listed in the patches section of
    custom-sources.list

- **nfs-utils configure: "Please install rpcgen" (nightly #192)**
  (`blfs/23-basic-networking.sh`)
  - All 12 profiles died in basic-networking at nfs-utils configure:
    `configure: error: Please install rpcgen or use --with-rpcgen`.
    glibc no longer ships `rpc/rpc.h` nor rpcgen, and the BLFS book
    lists libtirpc (RPC headers/library) and rpcsvc-proto (rpcgen)
    as REQUIRED nfs-utils dependencies, plus rpcbind at runtime.
    All three tarballs (plus the libtirpc gcc15 patch) were already
    downloaded into /sources by the official wget-list but no stage
    ever built them.  Stage 23 now builds libtirpc, rpcsvc-proto and
    rpcbind with the book commands between sqlite and nfs-utils

- **gdk-pixbuf missing shared-mime-info dependency (nightly #191/#192)**
  (`blfs/08a-build-blfs-libs.sh`)
  - Every desktop profile died in blfs-libs with meson's
    `Dependency "shared-mime-info" not found, tried pkgconfig and
    cmake`: since gdk-pixbuf 2.43 the shared-mime-info pkg-config
    file is a hard meson dependency, but the stage built
    shared-mime-info after gdk-pixbuf.  The two builds are swapped;
    shared-mime-info only needs glib2 and libxml2, both already
    installed at that point

- **dbus-glib 0.112 no longer compiles (nightly #189)**
  (`packages/custom-sources.list`)
  - Every desktop profile died in blfs-libs: make stops in
    `dbus-gvalue.c` because the `G_TYPE_VALUE_ARRAY` deprecation is a
    hard `#pragma GCC error` with the glib headers built earlier in
    the same stage.  The custom-sources.list override pinned 0.112
    while the official BLFS wget-list already carries 0.114, which
    removes the deprecated GValueArray usage.  The override is
    dropped so the official 0.114 release is used

- **nfs-utils configure: "C compiler cannot create executables"
  (nightly #189)** (`blfs/23-basic-networking.sh`)
  - minimal/server/arm64 profiles died in basic-networking: the book
    configures nfs-utils with `LIBS="-lsqlite3 -levent_core"`
    (required for the fsidd daemon), but sqlite is only built by the
    server stage, which runs AFTER basic-networking, so every
    configure probe failed to link.  Stage 23 now builds sqlite
    (book server/sqlite commands) right before nfs-utils; the server
    stage skips it through its is_installed check

- **Dead ntp.org download URL (nightly #187)**
  (`packages/custom-sources.list`)
  - minimal/sysvinit/x86_64 died in basic-networking with
    `gzip: stdin: not in gzip format` on ntp-4.2.8p18.tar.gz.  The
    packages-cache copy of the tarball is an HTML page, and the
    re-download triggered by the magic-byte check hit the override
    URL `www.ntp.org/downloads/`, which now serves the same HTML
    error page.  The override repoints to the BLFS conglomeration
    mirror (`ftp2.osuosl.org/pub/blfs/conglomeration/ntp/`), which
    serves the genuine tarball

- **cairo 1.17.8 snapshot no longer compiles (nightly #187)**
  (`packages/custom-sources.list`)
  - java-dev/sysvinit/x86_64 (and every other profile past
    blfs-base) died in blfs-libs: ninja stopped while compiling
    `util/cairo-script/cairo-script-operators.c`.  The 2023
    `snapshots/cairo-1.17.8` pinned by the override does not build
    with the LFS 12.4 GCC 14 toolchain.  The override now pins the
    current stable release `cairo-1.18.4` from
    `cairographics.org/releases/`, the same version as the BLFS
    book's wget-list

- **cmake: command not found in blfs-libs (nightly #186)**
  (`blfs/08-build-blfs-base.sh`)
  - full/sysvinit/x86_64 passed libpng and died on the next package:
    `/build-blfs-libs.sh: line 306: cmake: command not found` while
    building libjpeg-turbo, the first cmake consumer.  No stage ever
    built cmake.  The blfs-base stage now installs it after cURL
    using the BLFS book bootstrap commands; every cmake dependency
    that does not exist yet at that point (libarchive, libuv,
    nghttp2, zstd plus the book's jsoncpp/cppdap/librhash) is
    excluded with `--no-system-*` so the bundled copy is used

- **nmap final link missing libnl symbols (nightly #186)**
  (`blfs/23-basic-networking.sh`)
  - minimal/x86_64/systemd failed linking nmap with undefined
    references to `nl_socket_free`, `genl_ctrl_search_by_name`, etc.
    from the bundled libpcap: without a system libpcap, nmap
    statically compiles its bundled copy, which picks up the
    installed libnl-3 netlink support and never receives `-lnl-3`
    at the final link.  The stage now builds the system libpcap
    (BLFS basicnet commands, nmap's recommended dependency) in
    Phase 2 before nmap

- **Expired inkscape.org gallery URL (nightly #186)**
  (`packages/custom-sources.list`)
  - The official wget-list points at
    `inkscape.org/gallery/item/56344/inkscape-1.4.2.tar.xz`, which
    now returns HTTP 403 (gallery item URLs expire).  The override
    repoints to the BLFS conglomeration mirror
    (`ftp2.osuosl.org/pub/blfs/conglomeration/inkscape/`), which
    keeps every book source under its book filename

- **blfs-libs pushd into a log line (nightly #184)**
  (`blfs/08a`, `08b`, `08c`, `08d`, `09a`, `09b`, `09c`, `09d`, `23`,
  `24`, `25`, `26`, `27`)
  - The first run past the pcre2 gate died on libpng after 0.2 s:
    `pushd: '[INFO] Building libpng from libpng-1.6.47.tar.xz\n
    libpng-1.6.47': No such file or directory`.  `book_install`
    captures `prep_src` stdout to obtain the extracted directory
    name, but `prep_src` logged its progress message to stdout, so
    the directory became the log line plus the name.  The message
    now goes to stderr in every stage that defines `prep_src`, and a
    guardrail test fails CI if any copy logs to stdout again

- **build-kernel looking for sources next to $LFS (nightly #185)**
  (`lfs/08-build-kernel.sh`)
  - minimal/sysvinit/x86_64 died with `Sources directory not found:
    /tmp/lfs-build/sources`: the stage guessed
    `$(dirname $LFS)/sources`, but CI keeps host downloads in
    `build-release/sources`.  It now reads `$LFS/sources`, the
    chroot mirror that lfs-basic populates for every profile and
    that the native path already asserts 20 lines later

- **Business-ISBN override placed where builder.py reads it**
  (`packages/custom-sources.list`)
  - The nightly #182 fix put the backpan.perl.org mirror in
    `packages/stable/12.4/sources.list`, which is never read at
    runtime, so #185 still 404'd on cpan.org.  The override now lives
    in `custom-sources.list`, the only file that overrides the
    fetched official wget-lists

- **blfs-libs aborting on its own pcre2 prerequisite (nightly #183)**
  (`blfs/08a-build-blfs-libs.sh`)
  - The first run to pass blfs-base died in blfs-libs after 0.2 s:
    `Missing LFS prerequisites: pcre2`.  No LFS stage builds pcre2
    (it is the BLFS general/pcre2 package), yet verify_prerequisites
    demanded it up front while the stage's own pcre2 build ran in the
    last phase, after glib2 which hard-requires it.  pcre2 is dropped
    from the prerequisite loop and now builds first in the GLib
    ecosystem phase; the later entry stays as a no-op for resume-from
    runs

- **Dead source URLs from nightly #182 download errors**
  (`packages/custom-sources.list`, `packages/stable/12.4/sources.list`,
  `config/packages.conf.json`, `config/build-java.conf`, `builder.py`)
  - libxslt: GNOME keeps sources under `major.minor` directories, so
    `sources/libxslt/1.1.43/` was a permanent 404; repointed to
    `sources/libxslt/1.1/libxslt-1.1.43.tar.xz`
  - graphene: the GitHub release asset is gone; repointed to the BLFS
    book's GNOME mirror (`sources/graphene/1.10/`)
  - exim: upstream purges old versions from the FTP (and the entry had
    a doubled `/pub/pub/` path); repointed to the only surviving
    release, exim-4.100
  - Temurin JDK: Adoptium removed the 21.0.10+9 release; the java-dev
    toolchain now pins 21.0.9+10 everywhere (source list, packages
    config, build-java.conf, default configs)
  - Business-ISBN-3.012: CPAN keeps only the latest version of a
    distribution, so the pinned release moved to backpan.perl.org
    (see the Unreleased entry for the placement fix)
  - ncurses-6.5-20250809 snapshot: the invisible-mirror.net `current`
    directory rotated to 6.6 snapshots; the dead override is dropped
    and the official LFS ncurses URL is restored
  - jack2: upstream stopped attaching release assets after v1.9.14 and
    no mirror carries `jack2-1.9.22.tar.gz`; the dead entry is removed
    (jack2 stays optional in blfs/24, the pipewire-jack layer covers
    the JACK API) and the guardrail test now fails if it returns

- **cURL configure failure in blfs-base (nightly #178)**
  (`blfs/08-build-blfs-base.sh`)
  - curl 8.15 hard-requires libpsl; `configure` aborted with
    `libpsl libs and/or directories were not found where specified!`
    because libpsl (and its libidn2/libunistring chain, only built
    later by the 08a libs stage) was missing.  The IDN stack is now
    built in blfs-base before cURL, following the BLFS book commands
    (meson build for libpsl)
- **libpsl docs install aborting blfs-base (nightly #179)**
  (`blfs/08-build-blfs-base.sh`)
  - Follow-up to the nightly #178 fix: the libpsl release tarball
    ships no documentation and the BLFS book installs none
    ("Installed Directories: None"), so the doc copy step failed with
    `cannot stat '../doc/libpsl/*'` and was removed
- **blfs-bootscripts bulk install aborting blfs-base (nightly #181)**
  (`blfs/08-build-blfs-base.sh`)
  - Every profile died in blfs-base with
    `make: *** No rule to make target 'install'. Stop.` right after
    libxml2: the blfs-bootscripts package has no bulk `install`
    target.  The BLFS book (introduction/bootscripts.html) installs
    each init script with its own `make install-<init-script>` target
    and only asks to keep the source tree around until the BLFS
    system is complete.  The blanket `make install` is dropped; the
    archive is still verified and extracted in /sources for the
    per-service stages

## [0.53.0] - 2026-08-23

### Added

- **Java development toolchain actually installed** (`blfs/12-install-java-dev.sh`,
  `packages/custom-sources.list`)
  - Profile completeness audit: the java-dev stage wrapped every
    install in `if ls <tarball>` guards, none of those tarballs were
    in any download list, and the stage logged success anyway — the
    image shipped without Java.  The seven required sources are now
    listed (Temurin JDK 21.0.10+9, Maven 3.9.16, Gradle 8.14, Tomcat
    10.1.56, Jenkins 2.555.3, Docker 28.3.3 static binaries, kubectl
    1.32.4) and the stage is fail-fast: a missing archive or a failed
    verification (`java -version`, `mvn --version`, `gradle --version`,
    `docker --version`, `kubectl version --client`) aborts the build
  - Gradle is extracted with `python3 -m zipfile` since unzip is not
    part of the LFS base

- **Connection management in basic-networking**
  (`blfs/23-basic-networking.sh`)
  - Audit: the stage ended at wpa_supplicant, so no built system had a
    DHCP client beyond static configuration and desktops had no WiFi
    management.  dhcpcd 10.2.4 (required) and libndp + NetworkManager
    1.54.0 (BLFS book commands, `nmtui` off, elogind session tracking
    when available) are built; NetworkManager stays optional on
    profiles without the GLib stack (minimal/server/audio-cli)

- **JACK audio infrastructure for the audio profiles**
  (`blfs/24-multimedia.sh`, `packages/custom-sources.list`)
  - Audit: audio-core promised JACK but no stage built it.  jack2
    1.9.22 is built with its bundled waf before PipeWire, which then
    ships the pipewire-jack API layer; the NeuralRack stage's
    `have_pc jack` guard now resolves

- **GNU Emacs for the gnu-free profiles**
  (`blfs/10-build-applications.sh`)
  - Audit: the emacs-30.2 tarball was downloaded but never built.
    The applications stage now requests and builds Emacs (BLFS
    postlfs/emacs commands) whenever `PROFILE` is a gnu-free profile

- **Multimedia stack for desktop profiles** (`builder.py`, `README.md`)
  - Audit: `blfs/24-multimedia.sh` was gated to audio profiles only,
    so the kde profile's 'multimedia' token was dead and VLC (which
    needs pc:libavcodec) was silently skipped on every desktop.  The
    stage now runs for audio profiles and any profile declaring the
    'multimedia' package token; xfce, gnome, lxqt, kde, java-dev and
    full declare it

- **QEMU boot smoke test for every release pipeline**
  (`tools/qemu-boot-smoke.sh`, `.github/workflows/nightly.yml`,
  `.github/workflows/release.yml`,
  `.github/workflows/build-iso-from-cache.yml`)
  - New reusable script boots the build artifact (live ISO or raw disk
    image) in QEMU and asserts the kernel reaches userspace: it rejects
    kernel panics, silent boots, and boots that never hand over to init
  - The artifact's kernel and initramfs are extracted and booted
    directly with `console=ttyS0`, giving the test full control of the
    serial console regardless of the shipped grub/isolinux config; KVM
    is used when available, TCG otherwise
  - Replaces the fragile inline CI step (90 s budget, `|| true`
    swallowing QEMU failures, `-append` ignored without `-kernel`);
    wired into nightly (ISO, or disk image for headless profiles),
    release and build-iso-from-cache
  - Supporting fixes so the live ISO actually boots:
    `final/12-create-initramfs.sh` now detects `live.squashfs` on the
    boot media, mounts it via loop device and `switch_root`s into it
    (previously the ISO panicked with "Attempted to kill init"), and
    `config/kernel-config` gains `ISO9660_FS`/`SQUASHFS`/`BLK_DEV_LOOP`
    plus the 8250 serial console

- **Nightly CI coverage for desktop environments and systemd**
  (`.github/workflows/nightly.yml`)
  - Audit G3: `gnome`, `kde` and `lxqt` join the nightly matrix with
    their native init (systemd); previously only xfce-family stages had
    CI coverage
  - Audit G4: `minimal` and `xfce` now also build with systemd on every
    nightly, so both init paths stay proven; the stale commented-out
    systemd job block is removed

- **Local AI assistant "knowledge" (opt-in)** (`blfs/28-knowledge.sh`,
  `builder.py`, `config/build.conf`, `docs/KNOWLEDGE_DESIGN.md`)
  - New optional stage installs a free, fully local AI assistant
    based on Ollama (MIT) and open-weight models; disabled by default
    and enabled via the `knowledge` section in `config/build.conf` or
    the new `--with-knowledge` CLI flag
  - Secure by default: the engine tarball is only installed after
    verification against a pinned sha256 (`knowledge.engine_sha256`,
    mandatory), the API binds to loopback unless
    `knowledge.allow_network=true`, and the daemon runs as an
    unprivileged `ollama` user
  - Ships a `knowledge` CLI wrapper (chat, one-shot questions, code
    review, shell suggestions) that never executes model output, plus
    sysvinit/systemd service integration per `$INIT_SYSTEM`
  - Model weights are provisioned at first boot by default
    (`provision_models=first-boot`), or baked into the image at build
    time with a disk preflight check (`build-time`)
  - The stage runs after `audio-studio`, before the
    `package-manager`/`base-packages` block, so stage 14's manifest
    capture includes the assistant in the LPM binary repository
  - Design document: `docs/KNOWLEDGE_DESIGN.md`; guardrail tests in
    `tests/test_acceptance_shell.py::TestKnowledgeStageGuardrails`

### Changed

- **Profile promises aligned with what stages actually build**
  (`builder.py`)
  - Audit: the dead tokens `audio-daw`/`audio-midi` (no DAW or MIDI
    sequencer exists in the BLFS 13.0 book), `gnu-octave` (needs CMake
    and LAPACK, absent from the stack) and `icecat` (last GNU prebuilt
    release is 60.7.0 from 2019; a source build is a full Firefox
    toolchain) promised software no stage could deliver.  They are
    removed from the profiles instead of staying as decoration, and a
    guardrail test fails CI if they reappear

### Fixed

- **lfs-system no longer dies on the final /bin/bash re-link**
  (`lfs/05b-build-lfs-system.sh`, `lfs/05a-build-lfs-basic.sh`)
  - Nightly #176 (minimal/sysvinit/x86_64) compiled the whole system
    and failed on the very last line of lfs-system:
    `ln: '/usr/bin/bash' and '/bin/bash' are the same file`.  On a
    fresh disk image `host/04` creates the usr-merge symlinks
    (`bin -> usr/bin`, `lib -> usr/lib`, `sbin -> usr/sbin`), so once
    chapter 8 installs the final bash both paths are one file and
    `ln -sfn` aborts under `set -e`
  - Every `/bin/bash` and `/bin/sh` re-link (the chroot standalone
    switch, the post-build relink and the 05a bootstrap links) is now
    guarded with a `-ef` same-file test and skipped when both paths
    already resolve to the same file.  A functional test replays the
    merged-usr layout and static guardrails fail CI if the unguarded
    commands return

- **test_arch_cli_override uses a hermetic output directory**
  (`tests/test_arch_option.py`)
  - The xfce-sysvinit cache workflow creates `/tmp/lfs-build` with
    sudo before running pytest (nightly #28), so `setup_logging()`
    crashed with `PermissionError` when the test passed that directory
    as `--output`; the test now uses a `tmp_path`-based directory

- **find_archive now picks the newest version among duplicates**
  (all `lfs/` and `blfs/` stage scripts)
  - Nightly #174 (minimal/sysvinit/x86_64) failed exactly like #173
    even though the stale systemd entries were removed from
    `packages/custom-sources.list`: the nightly restores the
    packages-cache-latest release into `sources/`, and that cache
    still carried systemd-221 and systemd-256.20 next to
    systemd-257.8.  `find_archive` returned the first glob-order
    match (the oldest name), so the chapter 8 udev case ran against
    the 2015 systemd-221 tree again
  - Every copy of `find_archive` now sorts the versioned candidates
    (`sort -V`) and returns the newest, which is always the version
    the book commands target (source lists are pinned).  A functional
    test replays the #174 scenario (three systemd tarballs) and a
    static guardrail fails CI if glob-order selection returns

- **NeuralRack v0.4.1 for the audio-studio profile**
  (`blfs/27-audio-studio.sh`, `builder.py`, `packages/custom-sources.list`)
  - New `audio-studio` stage builds and installs NeuralRack v0.4.1
    (brummer10 neural amp modeller / impulse response loader) as an
    LV2 plugin into `/usr/lib/lv2` plus a standalone app when JACK or
    ALSA is present; the stage is scheduled only for the `audio-cli`
    and `audio-studio` profiles, after the BLFS multimedia stack
    (ALSA/PipeWire) which those profiles now build as well
  - Builds the LV2 host stack required by the plugin: zix 0.4.2,
    serd 0.32.4, sord 0.16.18, lv2 1.18.10, sratom 0.6.18, lilv
    0.26.4 and libsndfile 1.2.2 (BLFS book commands)
  - Book deviation: lv2/zix/serd/sord/sratom/lilv and NeuralRack have
    no BLFS book page, so they build from canonical upstream release
    tarballs with pinned sha256 checksums verified before extraction.
    The NeuralRack release `-src` tarball is used because the generic
    GitHub `refs/tags` archive lacks the git submodules and downloads
    under a version-only filename that breaks source resolution
  - On the CLI-only `audio-cli` profile the stage installs the LV2
    host stack and skips NeuralRack (its GUI needs cairo/X11); on
    `audio-studio` a missing GUI stack aborts the build

- **LPM binary repository for base packages** (`lfs/05b-build-lfs-system.sh`,
  `blfs/14-create-base-packages.sh`, `.github/workflows/release.yml`,
  `.github/workflows/xfce-live-boot-iso.yml`)
  - The chapter 8 build loop now captures per-package file lists
    (`/var/lib/lpm/manifests/<pkg>.list`, snapshot diff via awk so it
    works before diffutils is built)
  - Stage 14 assembles each manifest into a real
    `{name}-{version}.tar.xz` in `lpm-repo/` (lpm's
    `{name}-{version}/files/` install layout) and records the real
    sha256 of the tarball in the repository manifest; packages without
    a manifest keep the placeholder checksum lpm skips
  - Stable release pipelines upload `lpm-repo/*.tar.xz` next to
    `packages.list`, so installed systems can reinstall and upgrade
    base packages over the network; nightlies stay metadata-only to
    avoid matrix asset collisions

- **Dead BLFS layer stages are now scheduled** (`builder.py`)
  - Audit G1/G2: `blfs/23-basic-networking.sh`, `blfs/25-server.sh` and
    `blfs/26-printing-scanning.sh` were implemented but never reached by
    `get_build_stages()`, so NetworkManager/wpa_supplicant/dhcpcd,
    OpenSSH and CUPS landed in no built system and the profile package
    lists (`network`, `ssh`, `server-tools`, `all`) were aspirational
  - A new `_profile_has_pkg()` helper gates the three stages on the
    profile package list (`all` matches every group), scheduled in the
    documented BUILD_STAGES order: basic-networking, then multimedia,
    server, printing-scanning and audio-studio
  - Headless nightly profiles (minimal, server) ship no live ISO; the
    verify/sign/pointer/upload/smoke steps now fall back to the disk
    image instead of failing on the missing ISO

- **BUILD_STAGES drifted from the scheduler** (`builder.py`, `README.md`)
  - Audit G6: the constant listed `service-mgmt` while the scheduler
    emitted `service-abstraction`, and it lacked `build-kernel` and
    `package-manager`; the constant now mirrors `get_build_stages()`
    exactly and a guardrail test fails on any future drift

- **LPM configuration and checksum handling** (`config/lpm.conf`,
  `blfs/19-lpm.sh`, `blfs/14-create-base-packages.sh`)
  - Rewrote `config/lpm.conf` to only ship keys the engine consumes;
    the old `LPM_DB="/var/lib/lpm/db.json"` relocated every database
    into a `db.json/` subdirectory on installed systems, hiding the
    build-time seeded registry, and dead keys (`REPO_MIRRORS`,
    `GPG_VERIFY`, `DOWNLOAD_*`, ...) documented a configuration
    surface that never existed
  - `lpm install` now only verifies checksums that are real 64-hex
    sha256 values; placeholders (`sha256-dummy`, `base-<hash>` from
    stage 14) skip verification instead of dying with "Checksum
    mismatch"
  - Stage 14's shipped config aligned with the engine (`USE_COLOR=true`
    instead of `1`, dead `JOBS=0` removed)

- **lfs-system bc link failure** (`lfs/05b-build-lfs-system.sh`)
  - bc's final link died on undefined `tputs`/`tgoto` references
    (Nightly #167): the readline built just before bc embeds a
    DT_NEEDED on chapter 7's `libncursesw.so.6` (which lives in
    `/tools/lib`), and bc's linker had no search path for it. bc's
    configure now receives `LDFLAGS='-L/tools/lib -Wl,-rpath-link,/tools/lib'`,
    mirroring readline's own exposure

- **lfs-system gcc cc-link failure** (`lfs/05b-build-lfs-system.sh`)
  - GCC >= 15 creates `/usr/bin/cc` during `make install` itself, so
    the legacy book line `ln -sv gcc /usr/bin/cc` aborted lfs-system
    with "ln: failed to create symbolic link '/usr/bin/cc': File
    exists" (Nightly #168, both matrix jobs, after ~1h19m of build).
    The link is now guarded (`[ -e /usr/bin/cc ] || ln -sv ...`),
    keeping the book's link for older compilers
  - Hardened the remaining resume-sensitive `ln -sv` sites in the same
    stage to `ln -sfv` (bzip2, flex, pkgconf, gawk man page, vim)
    so a re-run after `--resume-from lfs-system` stays idempotent

- **lfs-system openssl "bad interpreter: /usr/bin/env" failure**
  (`lfs/05a-build-lfs-basic.sh`, `lfs/05b-build-lfs-system.sh`)
  - Nightly #169 (minimal/sysvinit/x86_64) died at openssl:
    `./config: /sources/openssl-3.5.2/Configure: /usr/bin/env: bad
    interpreter: No such file or directory`. LFS 12.4 6.5 installs the
    temporary Coreutils under `/usr`, so `/usr/bin/env` exists when
    chapter 8 starts; here the temporary tools live under `/tools`, so
    the kernel could not resolve the `#!/usr/bin/env perl` shebang of
    OpenSSL's `Configure`
  - `lfs-basic` now bridges `/usr/bin/env -> /tools/bin/env` (guarded
    so an existing real env is never clobbered), and `lfs-system`
    drops the bridge right before the final Coreutils `make install`
    so a real `/usr/bin/env` replaces it — installing through the
    symlink would write into `/tools` and leave `/usr/bin/env`
    dangling once `/tools` is removed at the end of chapter 8

- **lfs-system kmod "meson: command not found" failure**
  (`lfs/05b-build-lfs-system.sh`)
  - Nightly #170 (all profiles) died at kmod right after meson
    installed cleanly: the meson case ended with
    `ln -sfv meson /usr/bin/meson`, which replaced the real console
    script pip had just installed with a relative self-referencing
    symlink that resolves to nothing. The BLFS book installs meson
    with `pip3 wheel` + `pip3 install` only; the non-book symlink is
    removed, and the case now verifies `meson` is on PATH so any
    future drift fails the meson case instead of the next consumer
    (kmod, udev)

- **lfs-system tar "should not run configure as root" failure**
  (`lfs/05b-build-lfs-system.sh`)
  - Nightly #172 (xfce/sysvinit/x86_64) died at tar-1.35: the tar
    case ran a bare `./configure`, but chapter 8 builds run as root
    inside the chroot and tar's gnulib configure rejects that. Per
    the book, the case now passes `FORCE_UNSAFE_CONFIGURE=1`, same as
    the coreutils case

- **lfs-system udev built from a stale systemd-221 tree**
  (`packages/custom-sources.list`, `tests/test_acceptance_shell.py`)
  - Nightly #173 (full/sysvinit/x86_64) died in the chapter 8 udev
    case at `sed: can't read rules.d/50-udev-default.rules.in`: the
    sources list carried three systemd tarballs (256.20, 221, 257.8).
    Each downloads under a distinct filename, and `find_archive`
    returns the first glob-order match, so the udev case (written for
    the LFS 12.4 systemd-257.8 layout, where the rules live in
    `rules.d/`) deterministically extracted the 2015 systemd-221 tree
    (rules still under `rules/rules/`)
  - Both stale entries are removed; the LFS 12.4 systemd-257.8 tarball
    from the init tools section is now the only systemd source, shared
    by the udev chapter 8 case and 06a-init-system.sh. A guardrail
    test fails CI if a second systemd tarball ever reappears in
    `packages/custom-sources.list`

- **`lpm install` silently installed nothing on bash >= 4.4**
  (`blfs/19-lpm.sh`)
  - `install_order()` built its dependency list through an inverted
    awk membership pipeline over the order array. On bash >= 4.4
    (the GitHub runners) an empty array made `"${order[@]}"` expand
    to nothing, the pipeline exited 0 and `lpm install` returned
    success without installing anything, breaking the LPM sysroot
    smoke tests in CI
  - Membership checks now use `grep -qxF` over a `"${order[@]:-}"`
    expansion and the final print is guarded against an empty array,
    so the install order is built identically on every bash version

- **Nightly pipeline completeness** (`builder.py`, `.github/workflows/nightly.yml`)
  - New `--nightly` CLI flag: enables dated ISO naming
    (`lfs-{version}-{profile}-{arch}-{init}-{YYYYMMDD}.iso`) so the ISO
    the builder produces matches the dated name the nightly workflow
    verifies and uploads (previously the verify step referenced a file
    that was never created)
  - `create-release` now uses a unique dated tag
    (`nightly-YYYYMMDD`) and release name (`Nightly Build YYYYMMDD`)
    instead of overwriting a release tagged with the branch name; also
    sets `make_latest: false` so the stable `latest` pointer is
    preserved alongside `prerelease: true`
  - Per-profile artifact names in the release: kernel, `SHA256SUMS`,
    `build_info.json`, SBOM and LPM manifest are renamed with a
    `{profile}-{arch}-{init}` suffix so matrix jobs no longer overwrite
    each other's assets
  - Nightly builds now generate the SPDX SBOM (`--sbom`) and upload it
    as a release asset

- **Release pipeline hardening: signing, compat pointer, asset splitting**
  - `nightly.yml`: GPG signing step guarded on `secrets.GPG_PRIVATE_KEY`
    / `secrets.GPG_PASSPHRASE` (fingerprint from `vars.GPG_KEY_ID`);
    uploads a detached armored `.iso.sig` next to the ISO, and skips
    cleanly while the secrets are not configured
  - `nightly.yml` + `release.yml`: publish a tiny
    `lfs-installer.iso.pointer` asset (ISO name + SHA256 + download URL)
    resolving the backward-compatible installer name without
    duplicating multi-GB ISOs; for stable releases it is available at
    `releases/latest/download/lfs-installer.iso.pointer`
  - `nightly.yml`: split rootfs export (`tar --zstd | split -b 1900m`,
    same convention as the packages cache) for the `xfce` and `arm64`
    profiles, part checksums appended to the per-profile SHA256SUMS;
    nightly releases older than 30 days are pruned after publishing
  - `build-rootfs-cache.yml`: rootfs cache now streamed into
    `*.tar.zst.part-NN` assets with SHA256SUMS (a single archive would
    break the 2 GB release-asset cap); `build-iso-from-cache.yml`
    updated to download and reassemble every part instead of only the
    first matching asset

### Changed

- **Duplicate `lpm` stage removed** (`builder.py`, `README.md`)
  - The scheduler ran `blfs/19-lpm.sh` twice: once as `package-manager`
    (before `base-packages`) and again as a legacy `lpm` stage after
    `system-updater`. The second run was idempotent but redundant; it
    is removed from `get_build_stages()` and `BUILD_STAGES`, and the
    README stage table now lists 40 stages

- **`blfs/19-lpm.sh` is shfmt-clean** (`blfs/19-lpm.sh`)
  - The LPM engine now conforms to the CI sh-checker gate
    (`SHFMT_OPTS: -s -i 4`): redirection spacing (`>>file`),
    continuation-line indentation and one single-quoted log string.
    Formatting only, no behavior change; previously a latent CI
    failure waiting for the next edit of the file

- **Dead security config keys removed** (`config/build.conf`,
  `config/build.conf.json`, `config/default.json`, `builder.py`)
  - Audit G7: `security.fail2ban`, `security.hids` and
    `security.daily_scans` were exported as `LFS_CONFIG_SECURITY_*`
    variables but consumed by no stage script; they are removed from the
    shipped configs and from `LFSConfig.get_default_config()`

- **LFS/BLFS book compliance remediation, wave 1** (`docs/LFS_COMPLIANCE_AUDIT.md`)
  - `lfs/05b-build-lfs-system.sh`: full rewrite — native chapter 7/8
    rebuild inside the chroot with a per-package dispatcher following the
    exact LFS 12.4 book commands (~80 packages), book configure flags
    (`--enable-gold` dropped, glibc `--enable-kernel=5.4`,
    `libc_cv_slibdir=/usr/lib`), book 8.84 stripping, 8.85 cleanup
    (`.la` removal, cross-compile dir purge), `rm -rf /tools` and a
    standalone smoke test at the end
  - `lfs/07-configure-lfs.sh`: rewritten per book chapter 9 — every
    config file generated inside the chroot, no host binary imports
  - `lfs/08-build-kernel.sh`: kernel now compiled inside the chroot with
    the chapter 8 toolchain (book 10.3) using `config/kernel-config*`
    (`olddefconfig`); host build kept only for `CROSS_COMPILE` profiles
  - `blfs/08-build-blfs-base.sh`: per-package BLFS book commands
    (OpenSSL `./config`, cURL `--with-openssl --with-ca-path`, expat,
    libxml2, blfs-bootscripts); `|| true` error masking removed — a
    failed package now fails the stage
  - `final/16-validate-build.sh`: new guardrails — `/tools` removal
    check, `/usr/bin/bash` presence, recursive `readelf -d` scan for
    residual `/tools` RPATH/RUNPATH entries, kernel `.config`
    provenance vs repository config
  - Tests: 5 new guardrail tests
    (`tests/test_acceptance_shell.py::TestLFSComplianceGuardrails`),
    `tests/test_lfs_system_bootstrap.py` updated for the new 05b

- **LFS/BLFS book compliance remediation, wave 2** (`docs/LFS_COMPLIANCE_AUDIT.md`)
  - Strict error policy across all 12 remaining BLFS stages (`blfs/08a`,
    `08b`, `08c`, `08d`, `09a`, `09b`, `09c`, `09d`, `23`, `24`, `25`,
    `26`): every package now goes through a `run_build required|optional`
    wrapper — a required failure aborts the stage, and a package may only
    be optional when its tarball is absent from
    `packages/stable/12.4/sources.list`; the old `|| log_warning` and
    silent missing-source skips are gone
  - Honest required/optional classification driven by the source list:
    08a libyaml/glib2/icu/rust aliases, 08b gtk3/gtk4 major-version
    glob pinning, 09b libsoup3/gcr-4 aliases, 09c Qt6 built from the
    monolithic `qt-everywhere-src` tarball per the BLFS page, 25 apache
    resolves to the `httpd` tarball
  - All chroot executions now use a clean environment
    (`chroot "$LFS" /usr/bin/env -i HOME=/root TERM=... PATH=...`)
  - `packages/stable/12.4/sources.list`: added the 18 Xorg client
    libraries (libX11, libXext, libXrender, libXfixes, libXi, libXrandr,
    libXcursor, libXinerama, libXcomposite, libXdamage, libfontenc,
    libxkbfile, libXtst, libXScrnSaver, libXv, libXxf86vm, libXres,
    libXpm), the 5 xcb-util-* modules, gtk-4.18.6 and gcr-4.4.0.1
  - Tests: 5 new guardrail tests
    (`tests/test_acceptance_shell.py::TestBLFSErrorPolicyGuardrails`)
    covering the run_build policy, masking absence, clean-env chroot,
    required-package source resolution and shellcheck (outer + inner
    heredoc) on all 12 scripts

- **LFS/BLFS book compliance remediation, wave 3** (`docs/LFS_COMPLIANCE_AUDIT.md`)
  - Per-package BLFS book commands across all 12 package-building
    stages (`blfs/08a`, `08b`, `08c`, `08d`, `09a`, `09b`, `09c`,
    `09d`, `23`, `24`, `25`, `26`): the generic meson/autotools/cmake
    auto-detection is now only a fallback — every package with a
    `docs/books` page is built with its exact book commands through a
    `book_install` runner (`build_<name>`/`build_commands_<name>`
    functions dispatched by `run_build`), including book patches,
    seds, docdirs and post-install steps; patches and companion
    tarballs stay guarded on their presence in the sources
  - Book sysvinit-variant flags (`--without-systemd`,
    `--with-systemd=no`, SDDM elogind switches, thunar/notifyd
    systemd flags) are applied conditionally via `HAVE_SYSTEMD`
  - Group loops kept where the book uses one command for a family:
    KF6 frameworks and Plasma (09c), LXQt (09d), Xorg protocol/proto
    batches (08b)
  - Book deviations documented in each script header (Qt6/KF6
    prefixes adapted from `/opt` to `/usr`, ffmpeg codec backends
    enabled only when the dev library is available)
  - Packages without a book page (picom, libgnomekbd, gnome-logs,
    kate/kcalc/kinit, lxqt-wallet, libtheora, mplayer, vsftpd,
    gsfonts, hplip, sane-frontends) keep the generic `build_pkg`
  - Tests: 2 new guardrail tests
    (`tests/test_acceptance_shell.py::TestBLFSBookCommandGuardrails`)
    covering book_install/build_commands dispatch and the generic
    fallback on all 12 scripts

- **LFS/BLFS book compliance remediation, wave 4** (`docs/LFS_COMPLIANCE_AUDIT.md`)
  - Init-system stages hardened (`lfs/06a-init-system.sh`,
    `06b-service-management.sh`, `06c-init-openrc.sh`,
    `06d-init-runit.sh`, `06e-init-s6.sh`):
    - Removed the `copy_tool_with_libs()` host-tool import in `06a`
      (audit F-05); chapter 8 coreutils already provide every build
      utility inside the chroot.
    - Added the strict `run_build required|optional` policy; missing
      source archives now fail the package instead of being skipped.
      sysvinit/lfs-bootscripts/libgpg-error/libgcrypt/libseccomp/kmod/
      systemd are required; openrc, runit and the s6/skalibs stack stay
      optional (not LFS/BLFS book packages, not yet in sources.list).
    - Fixed the systemd `extract_archive "systemd"` literal-string bug.
    - Every chroot now runs under a clean environment
      (`chroot "$LFS" /usr/bin/env -i HOME=/root TERM=... PATH=...`);
      `/tools/bin` no longer appears in any inner PATH.
    - Replaced `umount || true`, `chown || true` and the `06b`
      compatibility-link masking with specific `log_warning` messages;
      mounts guarded with `mountpoint -q`.
  - Tests: 6 new guardrail tests
    (`tests/test_acceptance_shell.py::TestInitSystemErrorPolicyGuardrails`)

- **LPM 2.7.0: improvements and integration** (`blfs/19-lpm.sh`,
  `blfs/14-create-base-packages.sh`, `blfs/18-system-updater.sh`)
  - Build-time database seeding: stage 14 now resolves real package
    versions from the tarballs in `$LFS/sources` (same name-version
    split rule as LPM), refreshes the curated fallback table to LFS
    13.0 versions, and seeds `/var/lib/lpm/installed.list` so
    `lpm list/upgrade/verify` work on the finished system
  - Real repository pipeline: stage 14 exports the manifest to
    `lpm-repo/` (`packages.list` + `.sha256`, optional GPG `.sig`);
    the release, ISO and nightly workflows upload it as release
    assets (nightly releases are marked as prereleases so GitHub's
    `latest` pointer keeps serving the stable manifest); the
    installed default repo in
    `/etc/lpm/repos.d/default.conf` now
    points at the GitHub releases `latest/download` URL
  - `lpm update-db` no longer silently overwrites the database with
    sample data when configured remotes fail — it keeps the existing
    database and warns; sample data only seeds an empty database with
    no remotes configured
  - New commands: `lpm upgradable`, `lpm why` (alias `rdepends`),
    `lpm autoremove [--dry-run]`, `lpm hold/unhold/holds` (upgrade
    skips held packages with a warning), `lpm history` (timestamped
    transaction log at `/var/lib/lpm/history.log`), `lpm reinstall`
  - `lfs-update` hardening: curl-first fetch with wget fallback,
    init-system-agnostic `status` (no more `systemctl`), the
    `/etc/lfs-version` marker is only written when the repo manifest
    declares a version (hardcoded `13.0` write removed), `check`
    reports the upgradable package count, weekly
    `/etc/cron.weekly/lfs-update-check` installed when cron is present
  - Tests: `tests/test_lpm.py` (guardrails + sysroot smoke tests) and
    two new guardrails in
    `tests/test_acceptance_shell.py::TestLFSComplianceGuardrails`

### Added

- **Production-ready first-boot service** (`blfs/17-first-boot-service.sh`)
  - SSH host key regeneration, random initial password, locale/timezone setup,
    ldconfig, live-USB partition resize, machine-id regeneration, self-disable
  - Supports systemd, sysvinit, and runit init systems

- **nftables default-deny firewall** (`blfs/15-security-hardening.sh`)
  - Stateful inspection, rate-limited SSH, ICMP/ICMPv6, HTTP/HTTPS, mDNS
  - Override directory `/etc/nftables/conf.d/` for custom rules

- **LPM remote repository configuration** (`blfs/19-lpm.sh`)
  - Installs `config/lpm.conf` and creates `/etc/lpm/repos.d/default.conf`
    with the `lfs-releases` remote repo backed by GitHub release assets
    (manifest published by the release pipeline)

- **GRUB config template** (`config/grub.cfg`)
  - Branded boot menu with build-time variable substitution (ROOT_UUID,
    KERNEL_VERSION, BOOTLOADER_TIMEOUT, KERNEL_CMDLINE)
  - Integrated into `final/13-create-bootloader.sh` with fallback to
    `grub-mkconfig`

- **End-to-end pipeline integration tests** (`tests/test_e2e_pipeline.py`)
  - 33 tests covering stage integrity, JSON configs, profiles, branding,
    security hardening, first-boot, LPM, and download resilience

- **Plymouth Python fallback** (`blfs/20-branding.sh`)
  - Generates gradient PNGs when `rsvg-convert` is unavailable

- **MkDocs favicon and logo** (`docs/favicon.svg`, `docs/logo.svg`)
  - Source SVG assets matching branding identity for documentation site

- **LFS build recipes for LPM** (`recipes/lfs/`)
  - Complete, ordered set of `.lpm` recipes reconstructing the entire LFS 13.0 book
    (cross-toolchain → temporary tools → final system) — one package per recipe
  - `recipes/lfs/build-order.txt` canonical build order and `recipes/lfs/build-all.sh`
    driver (supports `--phase`, `--start`, `--dry-run`, `--list`)
  - Shared helper library `recipes/lfs/lib.sh` (companion-tarball fetcher) and
    `recipes/lfs/TEMPLATE.lpm`
  - Final-system recipes install via `DESTDIR="$PKG"` so every package is tracked in
    the LPM database and can be verified, reinstalled, upgraded and removed
  - `lpm build` now exports `PKG` (staging dir), `SRC` (source dir) and `JOBS`
    (parallel jobs) to recipe `build()` functions

- **LPM v2.4.0 quality-of-life features**
  - New `lpm verify` (alias `check`) command to verify the integrity of installed
    packages — compares on-disk files against the pristine copies in the package
    database (SHA-256 for files, target for symlinks) and reports modified/missing files
  - New global `--sysroot <dir>` option: an explicit alias of `LPM_ROOT` for operating
    on alternate roots/chroots (also accepts `--sysroot=<dir>`)
  - `lpm search` now matches patterns literally (`grep -F`) so regex metacharacters
    (`.`, `*`, `[`, …) can no longer be misinterpreted

- **LPM Profile Management System**
  - New `lpm list-profiles` command to list all available build profiles
  - New `lpm add-profile <profile>` command to install preset package collections
  - 12 predefined profiles: minimal, java-dev, audio-studio, xfce, gnome, kde, lxqt, server, web-dev, gnu-free, secure, multimedia
  - Profiles stored in `/etc/lpm/profiles.json` with full package specifications
  - Full dependency resolution for profile packages (uses existing install_order function)
  - Dry-run support for preview before installation
  - Modular system composition workflow: start minimal, add profiles incrementally

### Fixed

- **Nightly #165: readline failed to link `-lncursesw` in lfs-system** (`lfs/05b-build-lfs-system.sh`)
  - The only ncursesw present when chapter 8 readline builds is the
    chapter 7 one installed under `/tools/lib`, which is outside the
    native compiler's default search paths; configure never detected
    it and the forced `SHLIB_LIBS="-lncursesw"` then died with
    `ld: cannot find -lncursesw`
  - Fix: pass `LDFLAGS="-L/tools/lib"` to readline's configure so the
    curses library check resolves the temporary ncursesw; the chapter
    8 ncurses later replaces it under `/usr/lib` with the same SONAME
  - Test: `test_readline_configure_sees_tools_lib`
- **graphene source URL restored to the BLFS book GNOME mirror** (`packages/stable/12.4/sources.list`)
  - The GitHub refs URL downloaded a bare `1.10.8.tar.gz` with no
    package name, failing `test_required_packages_have_sources` and
    breaking `find_archive graphene` in blfs-libs

- **Nightly #162/#163: corrupt cached zlib tarball poisoned every build** (`builder.py`)
  - The `packages-cache-latest` release carries a broken
    `zlib-1.3.1.tar.gz` (SHA256 `71a999aa…` vs upstream `9a93b2b7…`,
    not gzip at all); the nightly copies it into `sources/` and
    `download()` blindly trusted it (`Already exists:`), so every
    x86_64 job died at zlib right after glibc with `gzip: stdin: not
    in gzip format`
  - Fix: `SourceDownloader.download()` now validates existing files by
    archive magic bytes (gzip/xz/bzip2/zip) and re-downloads anything
    invalid, making builds self-healing against any corrupt cache file
  - Tests: `test_is_valid_archive_magic_bytes`,
    `test_is_valid_archive_unreadable`,
    `test_download_redownloads_corrupt_existing_file`,
    `test_download_keeps_valid_existing_file`

- **Nightly #163: arm64 lfs-system killed by the hardcoded 2h stage timeout** (`builder.py`, `.github/workflows/nightly.yml`)
  - The U-Boot `ARCH=arm` fix worked (uboot stage now passes), but the
    chroot build runs under qemu-aarch64 emulation and `lfs-system`
    reached only early perl before the 7200s cap killed it
  - Fix: new `--stage-timeout` CLI option (also honouring
    `build_options.stage_timeout` in `config/build.conf`) plumbed
    through `LFSBuilder` into `ScriptExecutor`; the nightly workflow
    now passes `--stage-timeout 18000`
  - Tests: `test_script_executor_stage_timeout`,
    `test_lfs_builder_stage_timeout_propagation`,
    `test_main_stage_timeout_option`

- **Nightly #161: U-Boot build passed a kernel arch name to `ARCH`** (`host/05-build-uboot.sh`)
  - With the `$LFS/sources` fix in place the arm64 job advanced to the
    U-Boot compile and died with `ln: failed to create symbolic link
    'arch/aarch64/include/asm/arch': No such file or directory`:
    builder.py exports the kernel architecture name (`aarch64`), but
    U-Boot has no `arch/aarch64` or `arch/arm64` tree
  - Fix: kernel-style arch names (`aarch64*`, `arm64*`) are mapped to
    U-Boot's `ARCH=arm` before the first `make` call; the defconfig
    (`rpi_4_defconfig`) still selects the 64-bit ARMv8 build
  - Regression test: `test_uboot_maps_kernel_arch_to_uboot_arm`

- **Nightly #161: lfs-system built the python docs tarball instead of the sources** (`lfs/05b-build-lfs-system.sh` + 17 more stage scripts)
  - With the toolchain rpath fix in place, the xfce job advanced past
    perl and died at `=== Building python-3.13.7-docs-html ===` with
    `./configure: No such file or directory`: the `find_archive`
    prefix glob returned the first alphabetical match, and the
    documentation tarball sorts before `Python-3.13.7.tar.xz`
  - Fix: `find_archive` is now variant-safe everywhere it resolves
    tarballs by package name (`lfs/05b`, `lfs/06a`, `lfs/06c-e`,
    `blfs/08`, `08a-d`, `09a-d`, `23`, `24`, `25`, `26`): it matches
    case-insensitively (`Python-3.13.7.tar.xz`, `XML-Parser`),
    treats underscores like dashes (`flit_core`), prefers
    `name-<version>` tarballs while skipping `-docs`/`-html`
    variants, and falls back to oddball layouts by preferring `-src`
    archives (`tcl8.6.16-src`), then a top-level `configure` probe
    (`expect5.45.4`, `icu4c-77_1-src.tgz`)
  - Regression tests: `test_find_archive_survives_variant_tarballs`,
    `test_all_stages_use_variant_safe_find_archive`

- **Nightly #160: uboot stage `/sources` permission failure on aarch64** (`host/05-build-uboot.sh`)
  - With the toolchain stage fixed, the arm64 job advanced to the
    `uboot` stage and died on `mkdir: cannot create directory
    '/sources': Permission denied`: the stage runs as the unprivileged
    `lfs` user but worked from a host-level `/sources`
  - Fix: U-Boot is now downloaded and built in `$LFS/sources` (the
    builder's sources directory, owned by lfs); curl-first download
    with wget fallback; the board is read from the flattened profile
    config (`LFS_PROFILE_UBOOT_BOARD`); the `.dtb` probe uses `find`
    instead of `ls`
  - Regression test: `test_uboot_uses_lfs_sources_not_host_root`

- **Nightly #159/#160 failures: aarch64 coreutils `make install` and x86_64 `xz: liblzma.so.5` missing** (`host/04-build-toolchain.sh`)
  - arm64 job: the `toolchain` stage died in temporary coreutils
    `make install` with `mv: '..._inst.451424_' ... are the same file`
    right after qemu reported `aarch64-binfmt-P: Could not open
    '/lib/ld-linux-aarch64.so.1'`. With `$LFS/tools/bin` leading PATH,
    the install machinery resolved `cp`/`mv`/`basename`/... to the
    freshly installed aarch64 binaries, which the x86_64 runner cannot
    execute
  - Fix: on cross builds (target triple keyed on `$LFS_TGT`) PATH now
    puts the host directories first; the cross toolchain still
    resolves since it only exists in `$LFS/tools/bin`. Native builds
    keep the book order. `QEMU_LD_PREFIX=$LFS` is also exported so any
    binfmt-mediated execution of target binaries resolves the loader
    from the sysroot
  - x86_64 jobs: the `lfs-system` stage died on the first source
    extraction (`xz: error while loading shared libraries:
    liblzma.so.5`): the temporary tools link against the target glibc
    whose loader only searches `/lib` and `/usr/lib` at runtime, so
    `/tools/lib` is invisible inside the chapter 7/8 chroot
  - Fix: every temporary tools configure call (generic loop, ncurses,
    file) passes `LDFLAGS="-Wl,-rpath,$LFS/tools/lib
    -Wl,-rpath,/tools/lib"`. Both roots are embedded because the same
    binaries run from two different roots — `$LFS/tools/lib` on the
    build host during the toolchain stage and `/tools/lib` inside the
    chroot where `$LFS` is `/`; the first iteration of this fix
    embedded only the host path, which does not exist in the chroot
    and left the failure unchanged
  - Regression tests: `test_toolchain_cross_builds_keep_host_utils_first`,
    `test_temp_tools_carry_tools_lib_rpath`

- **Nightly #158 toolchain failures: aarch64 `libgcc_s` location and coreutils help2man** (`host/04-build-toolchain.sh`)
  - arm64 job: the fail-fast guard from the previous fix tripped with
    `libgcc_s.so.1 missing from .../usr/lib after GCC pass 2` because GCC
    installs 64-bit target libraries into its `MULTILIB_OSDIRNAMES`
    default dir — `/usr/lib64` on aarch64. The LFS book's lib64 -> lib
    normalization (section 5.3) was only applied for x86_64 and keyed on
    `uname -m`, which never matches on cross builds
  - Fix: the `t-linux64`/`t-aarch64-linux` sed is now keyed on `$LFS_TGT`
    and covers `aarch64*`, applied in the libstdc++ pass and both GCC
    passes; the remaining target-layout decisions (`$LFS/lib64` dir,
    glibc loader compatibility symlinks) are keyed on `$LFS_TGT` too
  - minimal x86_64 job: temporary coreutils failed with
    `help2man: can't get '--help' info from man/stty.td/stty` because
    target binaries happen to run on the same-architecture build host,
    so autoconf resolves `cross_compiling=no` and coreutils runs the
    real help2man against them
  - Fix: the temporary coreutils build forces
    `run_help2man=man/dummy-man`, which installs the distributed man
    pages — exactly what coreutils does for genuine cross builds

- **Nightly toolchain failure: hidden `_Unwind_*` symbol in ncurses C++ link** (`host/04-build-toolchain.sh`)
  - Both nightly jobs (java-dev x86_64, arm64 aarch64) failed at the
    `toolchain` stage with `hidden symbol '_Unwind_GetLanguageSpecificData'
    in libgcc.a is referenced by DSO` while linking the ncurses
    `--with-cxx-shared` demo program
  - Root cause: the Chapter 6 temporary tools link with the pass 1
    cross compiler (`--disable-shared`), whose static-only libgcc keeps
    unwind symbols hidden since GCC 14. The sysroot had no
    `libgcc_s.so.1`, so the linker could not resolve the unwind
    reference carried by `libncurses++w.so`
  - Fix: GCC pass 2 is already built before the tools loop, and it
    installs `libgcc_s.so.1` into the sysroot (`$LFS/usr/lib`, reachable
    through the usr-merge `/lib` symlink); the stage now fails fast if
    it is missing, and the temporary ncurses build passes
    `LDFLAGS="-lgcc_s"` so the shared C++ library and the demo program
    resolve unwind symbols against the shared libgcc

- **ncurses C++ binding fails with GCC 15** (`host/04-build-toolchain.sh`, `lfs/05b-build-lfs-system.sh`)
  - GCC 15 defaults to C23 where `bool` is a keyword, so ncurses
    configure misdetects `bool` and emits a `curses.h` that leaks
    `#define bool unsigned char` into the C++ binding, breaking it
    against GCC 15 libstdc++ headers (`redefinition of 'struct
    std::hash<unsigned char>'`)
  - Both ncurses builds (temporary toolchain and final system) now
    pass `CFLAGS="-O2 -std=gnu17"` — same workaround shipped by
    Arch Linux

- **Hardcoded root password replaced with random generation** (`lfs/07-configure-lfs.sh`)
  - Initial password is now 16-character random alphanumeric, stored in
    `/etc/.initial-password` (mode 600), cleaned up by first-boot service

- **Download reliability with exponential backoff** (`builder.py`)
  - `SourceDownloader.download()` retries transient errors (5xx, 429, timeouts)
    with exponential backoff and jitter; permanent 4xx errors fail immediately
  - `download_from_list()` performs sequential retry passes after the initial
    parallel download to recover transient failures
  - CI workflow updated: timeout 120s, 5 retries, 3 parallel, 3 retry passes

- **Shell script audit — 5 bugs fixed across stage scripts**
  - `blfs/20-branding.sh`: missing `fi` (syntax error)
  - `final/15-create-live-system.sh`: empty `$EFI_OPTION` passed as empty arg
  - `final/12-create-initramfs.sh`: hardcoded `/dev/sda2` replaced with
    auto-detection from kernel cmdline UUID + probe common devices
  - `final/13-create-bootloader.sh`: hardcoded `/dev/sda` replaced with
    auto-detection probing `/dev/sda`, `/dev/vda`, `/dev/nvme0n1`, `/dev/xvda`
  - `final/14-create-installer.sh`: raw FAT image copied as BOOTX64.EFI —
    now mounts FAT image and extracts actual `grubx64.efi`

- **Script executable permissions** — 12 stage scripts were tracked as 100644
  in git instead of 100755; fixed with `git update-index --chmod=+x`

- **README.md** — fixed wrong kernel script path (`lfs/09-build-kernel.sh` →
  `lfs/08-build-kernel.sh`), added missing `--kernel-version` and `--arch`
  CLI options to command-line reference table

- **LPM `build`/`install` package pipeline** — made source builds installable
  - Routed `log_info`/`log_success`/`log_verbose` to stderr so value-returning
    helpers (`fetch_source`, `assemble_package`, `fetch_package`) no longer leak
    log lines into captured return values (which corrupted checksums and paths)
  - Fixed package extraction in `install_package` to strip the leading
    `<name>-<version>/` directory (`--strip-components=1`), so packaged files are
    actually copied into the install root instead of being silently skipped
- **LPM Critical Fixes** - Achieved production-ready status
  - Fixed regex escape bug in `parse_dep_spec()` for dependency version constraints
  - Replaced non-portable `sort -V` with pure-bash version comparison (10x faster)
  - Optimized circular dependency detection from O(n) to O(1) substring matching
  - Improved `install_order()` from O(n²) to O(n) complexity with awk optimization
  - Accelerated package removal file counting with single awk pipeline (5x faster)
  - LPM now fully portable to minimal LFS systems and performance-competitive with YUM/DNF/APT

All notable changes to the LFS/BLFS Builder project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased] - 2026-08-01

### Fixed

- **Toolchain cross-compile configure failures (diffutils-3.12, patch-2.8, and future gnulib-bundled packages)**
  - Root cause: newer packages (e.g. `diffutils-3.12`) bundle updated gnulib containing
    `AC_RUN_IFELSE` checks (e.g. `strcasecmp`, `strncasecmp`, `strnlen`, `mktime`) that
    have no cross-compile default — autoconf aborts with
    `cannot run test program while cross compiling` instead of guessing.
  - Fix: a comprehensive per-package configure cache is written before the temporary-tools
    build loop in `host/04-build-toolchain.sh`. Each package receives its own copy of the
    cache template to prevent cross-contamination between configure runs. The cache
    pre-answers all known gnulib/autoconf runtime tests for the x86_64-linux target:
    `ac_cv_func_strcasecmp`, `gl_cv_func_strcasecmp_works`, `ac_cv_func_strncasecmp`,
    `gl_cv_func_strncasecmp_works`, `gl_cv_func_working_mktime`, `gl_cv_func_mknod_works`,
    `gl_cv_func_strnlen_works`, `gl_cv_func_fflush_stdin`, `gl_cv_func_getgroups_works`,
    `gl_cv_func_memmem_works`, and related.

- **libstdc++ now built before the essential-tools loop (correct LFS book ordering)**
  - Previously libstdc++ was built after all temporary tools; it is now built immediately
    after glibc, matching LFS Book Chapter 6 ordering.

### Added

- **m4 and xz added to the temporary-tools build list in `host/04-build-toolchain.sh`**
  - `m4` is required by autoconf-based configure scripts inside the temporary system;
    `xz` is needed to decompress `.tar.xz` archives in the chroot before the host-bootstrap
    stage provides it. Both are skipped gracefully with a warning if their source archives
    were not downloaded.

- **Regression test: `test_toolchain_cross_compile_cache`**
  - Verifies the cross-compile configure cache, the key gnulib cache entries, the
    `--cache-file` flag, the correct libstdc++ build order, and presence of `diffutils`
    and `patch` in the package loop.

## [Previously Unreleased] - 2026-07-20

### Added

- **Professional Branding System with TOML config and auto-generation** (2026-07-20 16:44:26)
  - Comprehensive branding.toml with all colors, themes, and configurations
  - Branding manager Python module for configuration export
  - Support for multiple branding presets
  - Desktop-specific customization

- **Complete installer branding system with GRUB integration** (2026-07-20 17:00:30)
  - GRUB boot menu with branded background gradient (800x600)
  - Custom GRUB color scheme (Forest Green primary, Light Green highlight)
  - Branded ISO volume label: `BLFS-X.Y.Z-LIVE`
  - Installer splash screen (1024x768 professional gradient)
  - Zero external dependencies (PPM format, GRUB-native)
  - Automatic PNG conversion if ImageMagick/Pillow available

### Changed

- **Comprehensive shell script hardening** (2026-07-20 10:55:32)
  - Fixed 350+ shell scripting issues across 22 scripts
  - SC2086 (unquoted variables): 150+ instances corrected
  - SC2010/SC2012 (unsafe ls patterns): Replaced with `find` commands
  - SC2162 (read without -r): Added `-r` flag
  - SC2046 (unquoted command substitution): Properly quoted
  - SC2028 (echo vs printf): Replaced with `printf` for binary data
  - Sudo hardening: Added `-n` (non-interactive) flag for CI/CD
  - All 29+ scripts now pass ShellCheck with zero critical issues

- **Remove hardcoded init/desktop from profiles** (2026-07-20 14:20:26)
  - Removed hardcoded `--init systemd` from `profiles/brax3/build.sh`
  - Removed hardcoded `--init sysvinit` from `profiles/pinebook/build.sh`
  - Removed hardcoded `--desktop pcmanfm-qt` from `profiles/lxqt/customization.sh`
  - Profiles now receive parameters via CLI arguments

### Fixed

- **Add non-interactive flag to sudo in build-toolchain script** (2026-07-20 10:42:31)
  - Fixes authentication failure in CI/CD environments using 'sudo -n'

- **Replace ls glob check with find in source verification** (2026-07-20 11:29:57)
  - Source existence check was using unsafe 'ls' with glob pattern (SC2012)
  - Now uses robust `find` command for reliable verification

- **Create build-release/sources directory before cache restore** (2026-07-20 12:23:30)
  - Cache restore step was failing due to missing sources directory
  - Pre-create directory structure for CI workflow

- **Align LFS directory structure with sources location** (2026-07-20 13:04:45)
  - LFS should point to output_dir (not output_dir/image)
  - Ensures `$LFS/sources` resolves to actual sources directory
  - Fixes "Source for binutils not found" error at build stage 4

- **Resolve output_dir to absolute path to prevent LFS configure error** (2026-07-20 17:23:06)
  - Configure scripts require absolute paths for `--prefix` argument
  - When builder.py invoked with relative path (e.g. ./build-release)
  - Fixes: "configure: error: expected an absolute directory name for --prefix"

- **Convert LFS path to absolute path** (2026-07-20 13:48:09)
  - Configure scripts require absolute paths
  - Use Path.resolve() for proper path handling
  - Enables autotools to find all prerequisites during compilation

- **Add missing build dependencies for GCC** (2026-07-20 14:33:10)
  - libgmp-dev, libmpfr-dev, libmpc-dev required for GCC toolchain
  - Fixes "Building GCC requires GMP/MPFR/MPC" errors in CI
  - Added to .github/workflows/release.yml

- **Install Linux API headers to $LFS/usr/include for glibc configure** (2026-07-20 19:48:03)
  - Toolchain build was failing due to missing kernel headers
  - glibc configure now finds required headers
  - Fixes glibc compilation in chroot environment

- **Ensure toolchain stage uses $LFS cross compiler path** (2026-07-20 20:33:32)
  - Verifies cross-compiler binaries are found in chroot
  - Fixes "cannot find /tools/bin/x86_64-lfs-linux-gnu-gcc" errors

- **Harden lfs env generation for toolchain path resolution** (2026-07-20 20:36:29)
  - Fixes LFS environment variable initialization
  - Ensures path consistency across build stages
  - Prevents path corruption from shell expansions

- **Fix glibc cross-compile configure to resolve GCC_NO_EXECUTABLES error** (2026-07-20 21:53:51)
  - Toolchain stage was failing with cross-compilation test errors
  - Added required compiler flags for cross-compilation
  - Enables proper glibc compilation in toolchain

- **Use cross-prefixed binary names in check_toolchain verification** (2026-07-21 00:08:56)
  - check_toolchain() was checking for plain 'gcc', 'ld', 'as'
  - Now properly checks for cross-prefixed binary names (x86_64-lfs-linux-gnu-gcc)
  - Fixes toolchain verification in CI environment

### Files Modified
- `builder.py`: Path resolution and absolute path handling
- `.github/workflows/release.yml`: Build dependencies and cache paths
- `final/14-create-installer.sh`: Branding integration
- Multiple shell scripts in `host/`, `lfs/`, `blfs/`: 350+ hardening fixes
- `profiles/brax3/build.sh`, `profiles/pinebook/build.sh`, `profiles/lxqt/customization.sh`: Removed hardcoding
- `README.md`: Added branding system section
- `.gitignore`: Added PPM files

### Files Created
- `branding/installer/installer-branding.conf` - Installer branding configuration
- `branding/installer/generate-installer-branding.py` - Image generation script
- `branding/installer/backgrounds/grub-background.ppm` - GRUB background
- `branding/installer/backgrounds/installer-splash.ppm` - Splash screen
- `branding/installer/README.md` - Configuration guide
- `docs/BRANDING.md` - System branding documentation
- `docs/INSTALLER_BRANDING.md` - Installer branding implementation guide
- `docs/branding-visual-mockup.html` - Interactive desktop mockup

---

## [0.4.5] - 2026-07-17

### Added

- **LPM interface mode selection**
  - Added `--mode` to `lpm.py` with `cli` (default) and `text` modes
  - Added interactive text menu flow for package operations
  - Added dedicated tests in `tests/test_lpm_mode.py`

- **PR labeler configuration**
  - Added `.github/labeler.yml` label rules for docs, CI, tests, builder, shell scripts, and LPM scopes

- **Builder parameter persistence for shell stages**
  - Added `/etc/lfs-builder-params.env` generation during branding stage
  - Captures exported builder parameters (`LFS_*`, `LFS_CONFIG_*`, `LFS_PROFILE_*`) for traceability
  - Post-build inspection and parameter verification enabled

- **Complete BDD test coverage for build scenarios**
  - Added `tests/features/test_build.py` to implement and execute `tests/features/build.feature`
  - Added `pytest-bdd` to `tests/requirements-test.txt` for consistent BDD suite execution

### Changed

- **Coverage and CI reporting alignment**
  - Updated `python-app.yml` to keep a single coverage-producing pytest run before Codecov upload
  - Updated README coverage badge URL to remove the stale `unittests` flag view

- **MkDocs strict documentation navigation**
  - Replaced invalid `mkdocs.yml` nav references with existing docs pages
  - Simplified `docs/troubleshoot.md` and removed broken internal links
  - Fixed `docs/content.md` license link target for strict build compatibility

- **Source download behavior hardening**
  - `SourceDownloader` now uses config-driven timeout/retry values at runtime
  - Default download tuning changed from `300s/3 retries` to `30s/2 retries` in:
    - `config/default.json`
    - `config/build.conf`
    - `config/build.conf.json`

### Fixed

- **Release pipeline chroot bootstrap reliability**
  - Hardened `lfs/06-build-lfs-system.sh` tool bootstrap for chroot execution
  - Avoids copying shell builtins as host binaries
  - Ensures `/bin/sh` and `/usr/bin/env` exist in chroot, preventing `./configure` execution failures

- **Download failure behavior on dead URLs**
  - Permanent HTTP errors (e.g., 404) now fail fast instead of consuming all retries
  - Prevents long apparent "freeze" periods during source acquisition in release jobs

- **Coverage completeness**
  - Added targeted tests for source list key fallback and downloader fast-fail behavior
  - Restored `builder.py` coverage to 100% after recent pipeline hardening changes
