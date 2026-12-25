# DarkLab-port — UE 4.19 Android Build & Recovery Report

**Report date:** 2026-12-24  
**Repository:** https://github.com/h94687820/DarkLab-port  
**Working branch for CI investigations:** `ci/free-runner-preflight`  
**Engine target:** Unreal Engine 4.19.0 release  
**Status:** Investigation and Path A source fixes recorded; full engine build and APK are NOT yet completed.

---

## 1. Purpose and current objective

This report preserves the technical decisions, failures, verified fixes, and next steps for building the complete DarkLab game as an installable Android APK using free GitHub Actions runners where possible.

The user has a phone, not a desktop development machine, and does not have a paid build server subscription. Therefore:
- Prefer GitHub Actions free usage and genuinely free alternatives.
- Do not enable paid services or incur charges without explicit approval.
- Do not claim a successful APK until a complete build succeeds and the APK is installed and tested on a real Android device.
- A GamePad can be used for the initial gameplay evaluation even if the Path A touch cursor fails.
- Test Path A separately. Only if Path A is proven to fail on an actual APK may Path B be developed alongside it. Keep A in source, disabled/hidden by default if B is later adopted; do not delete A.
- Do not merge PR #1 or change `master` without explicit approval.

## 2. Verified repository and source state

### DarkLab project
- Repository: `h94687820/DarkLab-port`
- Main branch: `master`
- Path A fixes branch: `fix/path-a-android-safety`
- PR #1: https://github.com/h94687820/DarkLab-port/pull/1
- PR #1 remains **Open + Draft**, not merged.
- The project descriptor specifies Unreal Engine association `4.19`.
- Project Android settings verified in `Config/DefaultEngine.ini`:
  - Package: `com.darklab.port`
  - Minimum SDK: 21
  - Target SDK: 26
  - SDK API: `android-26`
  - NDK API: `android-21`
  - ARMv7 and ARM64 enabled
  - ES3.1 enabled; ES2 and Vulkan disabled
  - Landscape orientation
- Engine version file from Epic's `4.19.0-release` tag reports Major 4, Minor 19, Patch 0.

### Epic source access
The user confirmed browser access to the private EpicGames UnrealEngine repository after linking the Epic account to GitHub and accepting the organization invitation. GitHub Actions access was then verified using a Classic GitHub token stored as the repository Actions secret `UE_SOURCE_TOKEN`.

**Security:** Never paste the token into chat, logs, source files, workflow output, or this report. Keep it in GitHub Actions secrets. Do not print authorization headers. Do not ask the user to share the token.

### Exact Epic engine source reference
- Tag: `4.19.0-release`
- Peeled commit: `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`
- The authenticated `git ls-remote` probe succeeded and confirmed the 4.19 refs.

## 3. Problems encountered and resolutions

### 3.1 Epic UnrealEngine repository initially returned 404 / was inaccessible
**Symptom:** The user initially could not open the Epic source repository or the 4.19 branch.

**Resolution:** The user linked the Epic account with GitHub and accepted the Epic organization invitation. The user then confirmed that the repository and `4.19.0-release` tree were visible in the browser.

**Important distinction:** Browser access did not automatically mean that the GitHub connector/API or a GitHub Actions runner had credentials. Those were tested separately.

### 3.2 GitHub Actions could not clone Epic source anonymously
**Symptom:** The first access probe returned `could not read Username for 'https://github.com'`.

**Resolution:** A Classic PAT with repository access was stored in GitHub repository Actions secrets under the name `UE_SOURCE_TOKEN`. The authenticated probe then returned `GIT_EXIT_CODE=0` and `RESULT=UE_4_19_REFS_FOUND`.

**Method retained:** Use the secret only as an environment variable in the workflow; construct a temporary Git HTTP extraheader; never echo the secret; unset variables and remove the local Git extraheader after use.

### 3.3 Partial-clone checkout lost authentication
**Symptom:** The first Epic LFS/source checkout attempt failed because Git needed credentials again when fetching promised blobs during checkout.

**Resolution:** After cloning, the workflow writes the temporary authorization extraheader into the cloned repository's local Git config before checkout. It removes the header after the source inspection. The next preflight completed successfully.

**Reusable method:** For authenticated partial clones, authentication must remain available to Git during the later checkout/fetch phase, not just during the initial clone.

### 3.4 LFS counting initially reported zero incorrectly
**Symptom:** An early LFS parser reported zero based on an unsuitable parsing approach.

**Resolution/verification:** The workflow was changed to use `git lfs ls-files --long` and inspect actual working-tree pointer contents and declared sizes. The corrected preflight again reported:
- `LFS_POINTER_COUNT=0`
- `LFS_TOTAL_BYTES=0`
- `LFS_POINTER_PATHS_MISSING=0`
- No `.gitmodules` file was present.

**Caveat:** The recorded tag inspection found no LFS pointer paths using the corrected method. If a later checkout method or a different engine ref is used, repeat the LFS and submodule checks. Do not assume all future refs have identical asset requirements.

### 3.5 Runner did not contain Unreal Engine or Android build tools
**Symptom:** The first free-runner preflight showed no UnrealBuildTool, no `RunUAT.sh`, and no Android SDK/NDK in that preflight environment.

**Resolution:** No installation or compilation was attempted. Instead, separate source/toolchain inspection workflows were created to determine exact requirements before downloading large dependencies.

**Reason:** Standard GitHub-hosted runners do not include Epic's proprietary engine source/build environment automatically.

### 3.6 Path A source issues
A separate branch `fix/path-a-android-safety` was created from `master`; four files were changed and the work was submitted as Draft PR #1. `master` was not modified.

Recorded fixes:
1. `Source/DarkLab/VirtualMenuCursor.cpp`
   - If synthetic mouse-button injection fails, remove `LeftMouseButton` from `SyntheticPressedButtons` before notifying rejection.
   - Ensure `InjectButtonUp` only releases a button that is actually pressed, preventing orphan Up events.
   - Correct app-reactivation delegate wiring: `ApplicationHasReactivatedDelegate` calls `OnAppReactivated`, not `OnAppDeactivated`.
   - Keep `OnAppDeactivated` responsible for `ResetInteraction`.
   - On reactivation, refresh window bounds and resynchronize cursor state.
2. `Source/DarkLab/VirtualMenuCursor.h`
   - Add declaration for `OnAppReactivated()`.
3. `Source/DarkLab/MainPlayerController.cpp`
   - Remove per-frame warning logging from `PlayerTick`.
4. `Config/DefaultEngine.ini`
   - Normalize collision profile configuration by removing diff marker characters.
   - Restore `WorldStatic=ECR_Block` for Spectator.
   - Restore `Visibility=ECR_Block` for UI.
   - Preserve custom channels Activatable and Activator.

Commits:
- `f3030983a5a90e6d0158634a24c3723deb83b734`
- `4dd43dd92f6c9dbcd863520b4415087a5f4549b9`
- `23880ea637446524a955e42120bd3942e12ec4c5`
- `b16dcb8c8fdb6f123a6c84e70f527342d366b215`

These are source-level fixes only. They have not yet been validated by a complete Android build or device test.

## 4. Free GitHub Actions resource measurements

The free-runner preflight previously measured approximately:
- Ubuntu hosted runner
- 4 CPU cores
- 15 GiB RAM
- 145 GB total disk, about 85–90 GB free
- DarkLab checkout including restored LFS assets: about 1.8 GB
- DarkLab LFS: 395 objects, all restored in the project preflight; zero missing pointers
- Java present
- Android SDK/NDK and Unreal Engine build tools absent in that particular preflight

An Epic source checkout in the later UE 4.19 inspections was about 1.4 GB. The exact runner image was Ubuntu 26.04 in the recorded run.

**Resource warning:** These resources are not proof that compiling UE 4.19 is feasible. A full engine build may require substantially more disk, memory, CPU time, and dependencies than a source checkout. GitHub-hosted runners are ephemeral, so engine compilation and packaging must fit within the available job time and disk limits.

## 5. Latest UE 4.19 Android compatibility inspection

Workflow:
`.github/workflows/ue419-legacy-android-compatibility.yml`

Run:
https://github.com/h94687820/DarkLab-port/actions/runs/51531133391

Commit:
`d84f9d8046ec8b98ddd9b7c0da3ea343003ace79`

Result:
`LEGACY_ANDROID_COMPATIBILITY_INSPECTION_COMPLETE`

### Verified Android toolchain expectations in UE 4.19 source

The inspected `AndroidToolChain.cs` explicitly:
- Requires the environment variable `NDKROOT`.
- Searches for legacy NDK toolchain layouts and supports older Clang toolchains such as 3.6, 3.5, and 3.3, with a fallback to the generic LLVM toolchain path when it can parse `AndroidVersion.txt`.
- Builds paths to GCC 4.9 (with fallbacks) architecture toolchains such as `arm-linux-androideabi-4.9` and `aarch64-linux-android-4.9`.
- Uses legacy sysroot paths such as `platforms/android-<API>/arch-arm` and `arch-arm64`.
- Uses legacy GNU STL paths under `sources/cxx-stl/gnu-libstdc++`.
- Uses `sources/android/native_app_glue` and `sources/android/cpufeatures`.

The inspected runner had:
- Android platforms beginning at API 34 and newer; no API 26 platform was listed.
- Build Tools 34 through 37.
- NDK 27.3, 29.0, and 30.0.
- NDK 27.3 lacked:
  - `toolchains/arm-linux-androideabi-4.9`
  - `toolchains/aarch64-linux-android-4.9`
  - `sources/cxx-stl/gnu-libstdc++/4.9`
  - `platforms/android-21/arch-arm`
  - `platforms/android-21/arch-arm64`
- `sources/android/native_app_glue` was present.
- Java installations included Temurin 11, 17, 21, and 25. The prior report's statement that only Java 25 was present was inaccurate; the inspected runner has multiple Java installations.
- Project configuration requests SDK API 26 and NDK API 21.

**Conclusion:** The runner's preinstalled NDK 27+ is not a drop-in compatible toolchain for this UE 4.19 source. The legacy GCC/gnu-libstdc++ and platform sysroot paths expected by the engine are absent. The installed modern Android SDK platforms also do not directly match the project's configured API 26. This is a verified incompatibility of the preinstalled toolchain, not proof that UE 4.19 cannot be built with a separately installed legacy toolchain.

### Linux engine setup notes
The UE 4.19 Linux README inspected by the workflow mentions Clang 3.9.0, with 3.5–3.8 also potentially able to compile the engine, and at least 20 GB of free disk space. Its Linux setup script includes old distribution-specific package dependencies and Clang packages.

The runner is Ubuntu 26.04, substantially newer than the original supported Linux environments. Compatibility of the old setup script and dependencies is not yet proven.

## 6. Workflows and repository artifacts created

Previously created workflows:
- `.github/workflows/extract-darklab-patches.yml`
- `.github/workflows/free-runner-preflight.yml`
- `.github/workflows/epic-ue-access-probe.yml`
- `.github/workflows/epic-ue-auth-probe.yml`
- `.github/workflows/epic-ue-lfs-preflight.yml`
- `.github/workflows/ue419-android-toolchain-preflight.yml`
- `.github/workflows/ue419-legacy-android-compatibility.yml`

Important runs:
- DarkLab ZIP extraction: https://github.com/h94687820/DarkLab-port/actions/runs/51430271407
- Epic authenticated access probe: https://github.com/h94687820/DarkLab-port/actions/runs/51529729596
- Epic UE 4.19 source/LFS inspection: https://github.com/h94687820/DarkLab-port/actions/runs/51530633988
- Latest Android compatibility inspection: https://github.com/h94687820/DarkLab-port/actions/runs/51531133391

The first UE 4.19 Android preflight workflow is:
`.github/workflows/ue419-android-toolchain-preflight.yml`
It inspects runner packages, engine files, LFS pointers, and submodules without installing the Android toolchain or compiling.

## 7. Current blockers — not yet resolved

1. **Legacy Android NDK:** Need a compatible NDK distribution containing the toolchain and GNU STL layout expected by UE 4.19. Do not assume NDK r12b, r14b, or another version without validating it against the source and project.
2. **Android SDK API 26:** Need the appropriate SDK platform/build tools for the project's configured values, or a carefully tested configuration adjustment. Do not change project settings speculatively.
3. **Java:** Java 11/17/21/25 are installed on the runner, but the exact Java version required by UE 4.19's Android packaging/Gradle scripts must be established. Do not assume Java 25 is suitable.
4. **Linux host compatibility:** The runner uses Ubuntu 26.04. The old UE 4.19 Linux setup dependencies and compiler toolchain may not work on this image. A compatible container or older supported environment may be required.
5. **Engine setup dependencies:** `Setup.sh` / GitDependencies and any engine setup downloads have not been run. Their download size, disk impact, and duration must be estimated before execution.
6. **Build resource budget:** No full Unreal Engine build, project compile, Android package, or APK has been completed.
7. **Device test:** No APK has been installed or tested on the user's Android phone yet.

## 8. Recommended next steps

1. Inspect the full UE 4.19 Linux README, Android setup documentation, `Setup.sh`, `AndroidToolChain.cs`, and UAT/Gradle scripts for exact supported toolchain versions.
2. Identify an official, obtainable legacy Android NDK and SDK package combination compatible with UE 4.19. Confirm download availability and size. Avoid obsolete package guesses.
3. Test package installation and required directory layout in a disposable GitHub Actions job without compiling the engine. Verify all required binaries, sysroots, STL headers/libraries, and API levels.
4. Determine whether Ubuntu 26.04 can host UE 4.19, or whether a compatible older Linux container/image is needed. Check free-runner disk and job-time limits.
5. Only after these checks, estimate engine setup dependency size/time. Ask before any action that could incur cost; use free runners only by default.
6. If viable, run engine setup and a minimal engine/toolchain validation, then compile/package the full DarkLab Android project from the Path A branch with LFS enabled for the project checkout.
7. Publish the APK as a workflow artifact/release only after the build succeeds. Then the user installs and tests it on the actual phone.
8. First evaluate gameplay with the external GamePad if needed; test Path A cursor/touch independently.
9. Do not begin Path B unless Path A's failure is demonstrated on the actual APK.

## 9. Operational safety rules

- Keep all work isolated from `master` until the user explicitly approves integration.
- Keep PR #1 Draft and unmerged during validation.
- Never expose `UE_SOURCE_TOKEN` or any other credential.
- Do not download huge dependencies or run full engine compilation before checking disk/time budget.
- Do not use paid servers or services without explicit user approval.
- Do not report source inspection as a successful build.
- Record new failures, exact error messages, root causes, and tested resolutions in this report as work continues.

---

## 10. Current status snapshot

| Area | Status |
|---|---|
| Epic source access | Verified through Actions secret |
| UE 4.19.0 source ref | Verified |
| DarkLab project checkout/LFS | Previously verified complete |
| Path A source fixes | Committed on separate branch; Draft PR |
| Free runner resources | Measured |
| Preinstalled modern NDK compatibility | Incompatible with legacy paths inspected |
| Legacy NDK/SDK combination | Not yet selected or tested |
| Linux host compatibility | Not yet proven |
| Full engine build | Not started |
| Android APK | Not built |
| Real-device test | Not performed |


## 11. Historical Epic Android toolchain evidence (official documentation)

A further documentation check corrected an earlier uncertainty about the NDK version:

- Epic's Unreal Engine 4.20 release notes explicitly state that UE 4.19 used **Android NDK 12b**, with CodeWorks for Android **1R6u1**. Source: https://www.unrealengine.com/blog/unreal-engine-4-20-released
- Epic's Android-on-Linux quick-start documentation states that CodeWorks for Android 1R6u1 was bundled with Unreal Engine 4 from 4.16 onward and instructs users to install **JDK 8**. Source: https://dev.epicgames.com/documentation/unreal-engine/android-on-linux-quick-start?application_version=4.27
- These references support NDK 12b + CodeWorks 1R6u1 + JDK 8 as the historical compatibility target to investigate for UE 4.19. They do not yet prove that the archived installer can be downloaded and run successfully on Ubuntu 26.04 or within GitHub Actions.

This supersedes the earlier wording that the NDK version was wholly unknown. The exact historical target is now documented, but practical installation and compatibility remain untested.

### New workflow for the next verification step
`.github/workflows/ue419-codeworks-r12b-package-check.yml`

This workflow inspects the UE 4.19 source tree for bundled AndroidWorks/CodeWorks installers, setup scripts, download references, and version metadata. It deliberately does **not** execute installers or download SDK/NDK packages.

Run URL (workflow page):
https://github.com/h94687820/DarkLab-port/actions/workflows/ue419-codeworks-r12b-package-check.yml



## 12. CodeWorks package source inspection — completed 2026-12-24

Workflow:
`.github/workflows/ue419-codeworks-r12b-package-check.yml`

Run:
https://github.com/h94687820/DarkLab-port/actions/runs/51531393440

Commit:
`2de332cf5e54410baa054456f9e03366b9492d1f`

Run conclusion: **success**. The authenticated checkout of Epic's `4.19.0-release` source completed and the inspection found:

- Android extras directory: `Engine/Extras/AndroidWorks`
- Only matching installer/setup metadata file in that directory: `Engine/Extras/AndroidWorks/CodeWorksforAndroid.tps`
- No CodeWorks installer executable or Android NDK package was found in the inspected `Engine/Extras` tree.
- The metadata references the NVIDIA CodeWorks Android installer EULA: `https://developer.nvidia.com/codeworks-android`.
- No installer was executed and no SDK/NDK package was downloaded.
- Runner resources at the time: about 85 GB free disk and 14 GiB available memory.

This successful run means the source inspection succeeded; it does **not** mean CodeWorks or NDK r12b is installed or that an Android build is ready.

### Follow-up metadata inspection

A second, read-only workflow was committed to the same investigation branch:
`.github/workflows/ue419-codeworks-metadata.yml`

Commit:
`f16bef21721eca743c64dc235bd60a12f34eb0f2`

Its purpose is to print the exact contents of `CodeWorksforAndroid.tps` and inventory the AndroidWorks directory. It uses the existing `UE_SOURCE_TOKEN` secret safely and does not install or download anything. The GitHub connector could not directly read the private Epic repository file (API returned 404), so this workflow is the appropriate authenticated route. Its run has not yet been confirmed in this report.

### Next action

Check whether the metadata workflow started and retrieve its logs. Determine the exact installer source URL, package identifier, and version from the TPS metadata. Before downloading anything, verify that the source is official, still reachable, legally accessible to this user, and compatible with the runner. If the metadata only points to a discontinued installer, investigate official archived alternatives rather than using unverified mirrors.


## 13. Exact CodeWorks metadata and official NVIDIA archive verification — 2026-12-24

The follow-up workflow completed successfully:
https://github.com/h94687820/DarkLab-port/actions/runs/51531566185

Commit:
`f16bef21721eca743c64dc235bd60a12f34eb0f2`

Authenticated source file:
`EpicGames/UnrealEngine`, tag `4.19.0-release`, path `Engine/Extras/AndroidWorks/CodeWorksforAndroid.tps`.

Exact metadata findings:
- Name: `CodeWorks for Android`
- Date: `2016-06-07`
- Function: "Packaged downloader that gets development pack from Nvidia site"
- Justification: "We're using version 1R4, but intend to use all subsequent versions"
- EULA URL: `https://developer.nvidia.com/codeworks-android`
- The entire inspected `Engine/Extras/AndroidWorks` directory contained only this 760-byte TPS metadata file. No installer binary was present in that directory.
- This 2016 metadata is not proof that UE 4.19's intended Android toolchain is 1R4. The official UE 4.20 release notes explicitly identify NDK 12b and a new CodeWorks 1R6u1 installer replacing 1R5 before release. Thus 1R6u1 + NDK r12b remains the appropriate historical target for this project.

Official NVIDIA archive verification:
- Archive page: `https://developer.nvidia.com/codeworks-android-archive`
- It lists CodeWorks 1R6 and identifies archived releases as unsupported.
- The Linux 64-bit 1R6 download link redirects to NVIDIA login; the archive marks access as "RDP required".
- This confirms an official distribution path exists in NVIDIA's archive, but automated unauthenticated download is not currently verified. Do not attempt to bypass NVIDIA's access gate or use third-party mirrors.
- NVIDIA's current download center lists 1R6 as including NDK r12b, SDK 24.4.1, platform tools 24.0.1, and build tools 24.0.1.

Sources:
- Epic UE 4.20 release notes: https://www.unrealengine.com/blog/unreal-engine-4-20-released
- NVIDIA CodeWorks archive: https://developer.nvidia.com/codeworks-android-archive
- NVIDIA developer download center: https://developer.nvidia.com/tools-downloads

### Next safe step
The user may need to sign in to NVIDIA and verify whether their account can access the archived Linux 64-bit CodeWorks 1R6 package. Once a lawful official download is available, test its acquisition and inspect the archive in an isolated, disk-guarded workflow before installation. Do not start a full UE build yet.


## 14. NVIDIA CodeWorks archive access verification — 2026-12-24

Official NVIDIA archive page rechecked:
https://developer.nvidia.com/codeworks-android-archive

The archive page explicitly lists CodeWorks for Android 1R6 and marks it **RDP required**. Its Linux/64 link resolves to the NVIDIA Developer login page rather than a public direct download. This means:
- An official archive entry exists for CodeWorks 1R6 Linux/64.
- The download is gated behind NVIDIA account / Tegra Registered Developer Portal access.
- Automated anonymous download is not available from the observed link.
- No login, registration, or access-control bypass was attempted.
- No installer was downloaded or installed.

Official NVIDIA Developer Download Center content identifies CodeWorks 1R6 (release date 2017-03-01) as including:
- Android NDK r12b
- Android SDK 24.4.1
- Platform Tools 24.0.1
- Build Tools 24.0.1

This corroborates the NDK r12b package target. Epic's UE 4.20 release notes identify UE 4.19 with CodeWorks 1R6u1 and NDK 12b. NVIDIA's archive labels the package 1R6; the exact installer build/revision and whether the archived binary corresponds to the UE-specific 1R6u1 revision still need confirmation from the release notes / downloaded file metadata.

Official references:
- NVIDIA CodeWorks archive: https://developer.nvidia.com/codeworks-android-archive
- NVIDIA Download Center: https://developer.nvidia.com/tools-downloads/
- Epic UE 4.20 release notes: https://www.unrealengine.com/blog/unreal-engine-4-20-released

### Additional risk discovered
NVIDIA Developer Forum reports indicate that CodeWorks 1R6's installer may attempt to retrieve components from NVIDIA-hosted endpoints, and that later CodeWorks releases changed how Google-owned SDK/NDK components are obtained. This is community discussion, not a substitute for official package documentation. It means that obtaining the installer alone may not guarantee a fully unattended setup in GitHub Actions. Test the installer and its component acquisition in a disposable, disk-guarded workflow before treating it as a usable build dependency.

### Current safe next step
The user should sign in to the official NVIDIA Developer site and open the 1R6 Linux/64 archive entry. Confirm whether the account is allowed to access the file and whether a download begins. If NVIDIA requests Tegra Registered Developer Portal (RDP) approval, use the official NVIDIA registration process; do not use third-party mirrors or attempt to bypass the gate.

No engine build or Android package build was started in this step. No repository source or project configuration was changed. This report update itself is committed only to `ci/free-runner-preflight`.


## 15. User-provided NVIDIA archive screenshot — 2026-12-24

The user supplied a screenshot of the official **NVIDIA CodeWorks for Android Archive** page. The visible page text confirms:

- The archive lists CodeWorks 1R8 as the latest version and marks it **RDP required**.
- CodeWorks 1R7, **1R6**, 1R5, 1R4, and 1R3 are also individually marked **RDP required**.
- The page states archived versions are no longer supported.
- It provides a separate link labelled **AndroidWorks/Tegra Android Developer Pack Archive** for older CodeWorks releases.
- The screenshot does not show a successful login, RDP approval, direct installer URL, or an actual file download.

### Interpretation and next step
The screenshot confirms that selecting 1R6 on this archive page does not remove the RDP access requirement. The separate AndroidWorks/Tegra archive link is now the next official NVIDIA route to inspect for earlier releases, but its availability and any access requirements must be verified independently. Do not assume that an older package is more compatible or that it contains the exact UE 4.19-required CodeWorks 1R6u1 / NDK r12b combination.

No installer was downloaded or executed in this step. No engine build was started. This evidence is based on the user-provided screenshot and is recorded as such, not as an independently completed NVIDIA download test.


## 16. NVIDIA official archive links independently checked — 2026-12-24

Official NVIDIA web search and page text confirm the separate legacy archive path:
- The CodeWorks archive explicitly states that older releases are available as AndroidWorks/Tegra Android Development Pack downloads under the **AndroidWorks/Tegra Android Developer Pack Archive**.
- NVIDIA's official Tegra Registered Developer Portal page states that CodeWorks downloads are provided exclusively to Tegra Registered Developers. This explains the RDP gate shown on the archive page.
- NVIDIA's official Developer Tools Download Center describes CodeWorks 1R6 (2017-03-01) as including NDK r12b, SDK 24.4.1, Platform Tools 24.0.1, and Build Tools 24.0.1.
- NVIDIA's official Download Center currently describes 1R8 as NDK r18b / API 28, so it is not a drop-in replacement for the historical UE 4.19 target.

Official sources:
- CodeWorks archive: https://developer.nvidia.com/codeworks-android-archive
- Tegra Registered Developer Portal: https://developer.nvidia.com/rdp/tegra-registered-developer-portal
- NVIDIA Developer Tools Download Center: https://developer.nvidia.com/tools-downloads/

Important distinction: The existence of the separate AndroidWorks/Tegra archive is confirmed, but we have not yet established whether it is public, whether it contains a compatible 1R6u1 installer, or whether its downloads also require RDP. No attempt has been made to bypass access restrictions.

### Next investigation
Inspect the exact official AndroidWorks/Tegra archive destination linked from NVIDIA's CodeWorks archive page. If it is accessible, inventory its versions and metadata first; do not download or install a large package until the exact version, licensing/access requirements, and package size are clear.


## 17. Follow-through on NVIDIA's separate AndroidWorks/Tegra archive link — 2026-12-24

The exact link labelled **AndroidWorks/Tegra Android Developer Pack Archive** on NVIDIA's CodeWorks archive page was opened and followed.

Observed redirect chain:
1. Official CodeWorks archive page: https://developer.nvidia.com/codeworks-android-archive
2. The "AndroidWorks/Tegra Android Developer Pack Archive" link redirects to:
   https://developer.nvidia.com/industries/game-development
3. That page's "Access Legacy Tools" link leads to:
   https://developer.nvidia.com/legacy
4. The legacy tools hub lists NVIDIA CodeWorks as a product and provides a "Learn More" link, but that link redirects back to the general game-development hub rather than exposing an AndroidWorks/Tegra package listing or direct archive.

Conclusion:
- The old archive link currently does not expose a distinct browsable AndroidWorks/Tegra download archive through the observed public page path; it redirects to NVIDIA's current game-development hub.
- This does not prove that all legacy packages have been deleted from NVIDIA infrastructure, but it means this route currently provides no verifiable direct download for the UE 4.19-compatible package.
- Do not use guessed URLs, third-party mirrors, or access-control workarounds.

Sources checked:
- https://developer.nvidia.com/codeworks-android-archive
- https://developer.nvidia.com/industries/game-development
- https://developer.nvidia.com/legacy

No package was downloaded or installed. No engine build was started. The next research path should focus on official NVIDIA release-note/documentation references and other legitimate first-party package endpoints, while checking whether RDP access can be requested through NVIDIA's official process.


## 18. Official Google NDK r12b archive located and validation workflow added — 2026-12-24

A significant alternative to the NVIDIA CodeWorks installer was verified.

### Official archive evidence
Google's Android NDK Revision History links the r12b release to the official Android NDK "Unsupported Downloads" archive. The archive provides a direct Google-hosted Linux x86_64 package entry with:
- Filename: `android-ndk-r12b-linux-x86_64.zip`
- Official URL: `https://dl.google.com/android/repository/android-ndk-r12b-linux-x86_64.zip`
- Published size: **755,551,010 bytes**
- Published SHA-1: `170a119bfa0f0ce5dc932405eaa3a7cc61b27694`

This is a first-party Google download endpoint and does not require the NVIDIA RDP-gated CodeWorks installer. Epic's UE 4.19 release notes identify NDK 12b as the Android NDK version for UE 4.19; the UE 4.20 notes further mention CodeWorks 1R6u1 still using NDK 12b.

Official references:
- Android NDK revision history: https://developer.android.com/ndk/downloads/revision_history
- Official obsolete NDK package index: https://github.com/android/ndk/wiki/Unsupported-Downloads
- Google-hosted Linux archive: https://dl.google.com/android/repository/android-ndk-r12b-linux-x86_64.zip
- Epic UE 4.19 release notes: https://www.unrealengine.com/blog/unreal-engine-4-19-released
- Epic UE 4.20 release notes: https://www.unrealengine.com/blog/unreal-engine-4-20-released

### Validation workflow added
Workflow:
`.github/workflows/ue419-ndk-r12b-official-check.yml`

Commit:
`20ddf2fd0189e828bf96fafc8300f667a170cc98`

The workflow:
1. Uses a free GitHub-hosted Ubuntu 22.04 runner.
2. Requires at least 10 GiB free disk before downloading.
3. Downloads the NDK from Google's official URL.
4. Verifies the published SHA-1 before extraction.
5. Extracts the archive to the ephemeral runner and checks the legacy UE 4.19 paths:
   - GCC 4.9 ARMv7 and ARM64 toolchains
   - GNU STL 4.9 headers
   - Android API 21 ARM and ARM64 sysroots
   - native_app_glue and cpufeatures support directories
6. Does not alter the project, install anything persistently, or compile the engine/game.

### Status
The package's official source, expected size, and checksum are verified from Google's published archive index. The actual download, checksum match, and required directory layout have **not yet been validated by Actions**; that is the purpose of the newly added workflow. SDK platform 26, Build Tools compatibility, Java 8, and host Linux compatibility remain separate checks.


## 19. Official NDK r12b downloaded and verified successfully on GitHub Actions — 2026-12-24

Workflow:
`.github/workflows/ue419-ndk-r12b-official-check.yml`

Run:
https://github.com/h94687820/DarkLab-port/actions/runs/51532303560

Job ID: `159261276995`
Run conclusion: **success**
Runner: GitHub-hosted Ubuntu 22.04.5 LTS
Disk before download: 86 GB available.

### Actual download result
The runner downloaded the archive directly from Google's official endpoint:
`https://dl.google.com/android/repository/android-ndk-r12b-linux-x86_64.zip`

Verified:
- Actual archive size: `755551010` bytes.
- Actual SHA-1: `170a119bfa0f0ce5dc932405eaa3a7cc61b27694`.
- Published SHA-1 matched exactly.
- `NDK_CHECKSUM=PASS`.

Download completed in approximately 10 seconds on this runner. No manual upload from the user was needed. The package was downloaded and extracted only on the ephemeral GitHub Actions runner; it was not uploaded into the Git repository or retained as a workflow artifact. The runner workspace is ephemeral and the downloaded archive is not a permanent asset.

### Legacy UE 4.19 layout result
All checked paths were present:
- ARMv7 GCC 4.9 executable:
  `toolchains/arm-linux-androideabi-4.9/prebuilt/linux-x86_64/bin/arm-linux-androideabi-g++`
- ARM64 GCC 4.9 executable:
  `toolchains/aarch64-linux-android-4.9/prebuilt/linux-x86_64/bin/aarch64-linux-android-g++`
- GNU STL 4.9 headers:
  `sources/cxx-stl/gnu-libstdc++/4.9/include`
- Android API 21 ARM sysroot:
  `platforms/android-21/arch-arm/usr/include`
- Android API 21 ARM64 sysroot:
  `platforms/android-21/arch-arm64/usr/include`
- `sources/android/native_app_glue`
- `sources/android/cpufeatures`

Final workflow marker:
`RESULT=NDK_R12B_LAYOUT_COMPATIBILITY_PASS`

### Conclusion
This is the first fully verified acquisition of the correct legacy NDK package on the free GitHub-hosted runner. It proves the download source, checksum, archive integrity, and presence of the specific GCC 4.9 / GNU STL / API 21 layout expected by the UE 4.19 legacy Android toolchain inspection.

It does **not** yet prove a complete Unreal Engine 4.19 Android build. Remaining work includes Android SDK API 26 and Build Tools, Java 8, UE4.19 host Linux compatibility, engine setup/dependencies, and an actual compile/package test.

### Reproducibility note
For future game packaging projects, prefer downloading large official SDK/NDK archives directly inside a temporary CI runner, verifying the published checksum, extracting and validating required paths, and avoiding transfer through chat or manual upload. Preserve exact package URL, byte size, checksum, runner image, validation paths, and workflow run link in the project report.

No game source, project configuration, `master`, or PR #1 was changed by this validation.


## 20. Android SDK API 26 preflight workflow added — 2026-12-24

The project configuration on `fix/path-a-android-safety` was inspected directly:
- `SDKAPILevel=android-26`
- `NDKAPILevel=android-21`
- `MinSDKVersion=21`
- `TargetSDKVersion=26`
- ARMv7 and ARM64 enabled.

A dedicated GitHub Actions workflow was added:
`.github/workflows/ue419-android-sdk-api26-check.yml`

Commit:
`16d1aa7cc513ef3accfd000631ff0ceb7d8de501`

The workflow uses Ubuntu 22.04 and:
1. Checks for at least 10 GiB free disk.
2. Downloads Google's official Android command-line tools archive.
3. Verifies the published SHA-256:
   `4e4c464f145a7512b57d088ac6c278c03c9eea610886b35a5e0804e74eedf583`.
4. Uses Google's `sdkmanager` to check availability and install:
   - `platforms;android-26`
   - `build-tools;26.0.2`
   - `platform-tools`
5. Verifies `android.jar`, `aapt`, `zipalign`, and `adb`.

Official source references:
- Android SDK command-line tools: https://developer.android.com/tools
- Android SDK Manager: https://developer.android.com/tools/sdkmanager
- Official Android Studio download page (command-line tools archive and SHA-256): https://developer.android.com/studio

This workflow is a package-availability and layout preflight only. It does not modify project files, install SDK components persistently, or build Unreal Engine. Its execution result must be checked before declaring API 26 ready.

Java 8 remains a separate compatibility item; the SDK command-line tool runs under the runner's currently provisioned Java runtime for this isolated package test.


## 21. Android SDK API 26 preflight failure and diagnostic retry — 2026-12-24

First run: https://github.com/h94687820/DarkLab-port/actions/runs/51532845459
Conclusion: failure in the package-list/install step.

Verified successful stages:
- Ubuntu 22.04 runner had 86 GB free; disk guard passed.
- Google's Android command-line tools archive (~173 MB) downloaded.
- SHA-256 matched exactly: `4e4c464f145a7512b57d088ac6c278c03c9eea610886b35a5e0804e74eedf583`.
- Archive extracted successfully.

Failure evidence:
- The visible last diagnostic was `yes: standard output: Broken pipe` while piping license acceptance to sdkmanager.
- The job then exited with code 1.
- Package-list output had been redirected and not preserved as an artifact. Thus the logs do not prove whether sdkmanager failed or the subsequent package-name grep failed. API 26 availability remains undetermined.
- Runner Java was Temurin 11; compatibility of this current command-line tools release with Java 11 was not established.

Corrective retry:
Workflow `.github/workflows/ue419-android-sdk-api26-check.yml` updated in commit `dcf12413b72247e1e57817bf0074f718c285c352`.
- Sets up Temurin Java 17 with actions/setup-java@v4.
- Prints sdkmanager version.
- Separates license acceptance and package listing.
- Captures and prints sdkmanager stderr and package listing diagnostics on failure.
- Uses tolerant package matching.
- Retains disk guard and official archive checksum verification.

The push triggers a new run; its result must be checked before declaring SDK API 26 ready.

Reusable lesson: retain package-manager stdout/stderr and distinguish tool execution failure from package-name parsing failure. Test modern SDK manager runtime requirements separately from the legacy JDK required by UE 4.19.


## 22. Android SDK API 26, Build Tools 26.0.2, and Platform Tools verified — 2026-12-24

Workflow:
`.github/workflows/ue419-android-sdk-api26-check.yml`

Successful run:
https://github.com/h94687820/DarkLab-port/actions/runs/51532994916

Job ID: `159263531747`
Commit under test: `dcf12413b72247e1e57817bf0074f718c285c352`
Runner: Ubuntu 22.04.5 LTS
Java used for current Android command-line tools: Temurin 17.0.21+2
Free disk before installation: 86 GB.

### Confirmed package discovery
The Google SDK manager successfully listed:
- `platforms;android-26` — revision 2
- `build-tools;26.0.2`
- `platform-tools` — revision 37.0.3

### Actual installation and file validation
The runner successfully installed all three packages. The final verification checked:
- `platforms/android-26/android.jar` exists.
- `build-tools/26.0.2/aapt` is executable.
- `build-tools/26.0.2/zipalign` is executable.
- `platform-tools/adb` is executable.

Final markers:
- `ANDROID_API_26=PASS`
- `BUILD_TOOLS_26_0_2=PASS`
- `PLATFORM_TOOLS=PASS`
- `RESULT=ANDROID_SDK_API26_PREFLIGHT_PASS`

Installed SDK footprint: approximately 457 MB.

### Clarification of the previous failure
The diagnostic retry confirms that the earlier visible `yes: standard output: Broken pipe` message was not itself a fatal license-acceptance failure: on the successful run, the license command exited 0 despite that message. The first attempt's actual failing command was not captured sufficiently to identify its exact cause. The corrected run using Java 17 successfully listed and installed the required packages, so API 26 and Build Tools 26.0.2 are now verified available.

### Scope and limitations
This validates SDK package availability, installation, and required file paths on an ephemeral runner. It does not yet prove that UE 4.19's Android packaging scripts can use this SDK, nor that a complete engine or game build succeeds. The SDK installation is not persistent after the GitHub Actions job ends.

Next: inspect UE 4.19's Android build scripts and establish the appropriate JDK 8 distribution/checksum, then perform a bounded compatibility preflight before attempting a full engine build.


## 23. JDK 8 compatibility preflight workflow added — 2026-12-24

Added workflow:
`.github/workflows/ue419-jdk8-preflight.yml`

Commit:
`cba5773ac6416078e51c4b36ac02ea77f5793854`

Purpose:
- Install Temurin JDK 8 x64 on Ubuntu 22.04 using the maintained `actions/setup-java@v4` action.
- Verify the Java runtime, Java compiler (`javac`), and `keytool`.
- Record JAVA_HOME and Java version without exposing secrets.
- Keep a 10 GiB free-disk guard and a 20-minute job timeout.

Rationale:
- UE 4.19's historical Android setup targets the legacy Java 8 toolchain.
- The Android command-line tools preflight was successful under Java 17. This workflow tests JDK 8 independently rather than replacing the Java 17 runtime used by current SDK Manager.
- A later combined compatibility test must explicitly select Java 17 for SDK Manager installation/maintenance and Java 8 for the legacy UE 4.19 build process if the engine scripts require it.

Status at report update: workflow added; its execution result has not yet been checked. No engine source, game source, master branch, or PR #1 was changed.


## 24. JDK 8 installation and toolchain verification passed — 2026-12-24

Workflow:
`.github/workflows/ue419-jdk8-preflight.yml`

Run:
https://github.com/h94687820/DarkLab-port/actions/runs/51533239698

Job ID: `159264341719`
Runner: Ubuntu 22.04.5 LTS
Resolved distribution: Eclipse Temurin JDK 8.0.514+1 (x64)
JAVA_HOME was set to the JDK 8 installation.

Verified:
- `java -version`: OpenJDK 1.8.0_514, Temurin.
- `javac -version`: 1.8.0_514.
- `keytool`: executable and help command completed successfully.
- `$JAVA_HOME/bin/java`, `javac`, and `keytool`: executable.
- JDK 8 selected successfully as the active Java toolchain for this job.
- Disk guard passed with approximately 86 GB available before installation.

Final markers:
- `JDK8_RUNTIME=PASS`
- `JDK8_COMPILER=PASS`
- `JDK8_KEYTOOL=PASS`
- `JDK8_PREFLIGHT_RESULT=PASS`

Scope:
This confirms that the free Ubuntu 22.04 runner can install and execute a complete JDK 8 toolchain. It does not yet prove that UE 4.19's Android scripts, Gradle tasks, or packaging pipeline work with this JDK. JDK 8 was installed only for this ephemeral job; Java 17 remains the separately verified runtime for the current Android SDK Manager.

Next:
Inspect the exact UE 4.19 source scripts for JDK/Gradle selection, environment variables, and Android packaging commands. Then run a bounded, source-driven compatibility check before any full engine build. No APK has been built, and no master/PR changes were made by this preflight.


## 25. Source-driven UE 4.19 Android build-script inspection workflow added — 2026-12-24

Workflow:
`.github/workflows/ue419-android-script-inspection.yml`

Commit:
`2a7ba796a0d1f15cfefea77c55e9300ecf974fef`

Purpose:
- Use the authenticated Epic Games UnrealEngine source checkout at tag `4.19.0-release`.
- Keep the checkout sparse and limited to Android toolchain, build batch files, and AutomationTool source directories.
- Search the actual UE 4.19 source for JDK/Java, Gradle, SDK, NDK, CodeWorks/AndroidWorks, and related environment variables.
- Identify any Gradle wrapper/build configuration files in the inspected source.
- Preserve the secret-handling precautions: shell tracing disabled, token removed from the environment after constructing the temporary Git auth header, and the local Git extraheader removed after source operations.
- Use Ubuntu 22.04 and a 25-minute timeout; no full engine build and no APK packaging are attempted.

The workflow was added to the diagnostics branch and is triggered by the push. Its execution result has not yet been inspected at the time of this report update. Findings must be based on its logs, not assumptions based on later Unreal Engine versions.

No game source, master branch, or PR #1 was changed. No paid runner or service was used.


## 26. First UE 4.19 Android source-inspection run exposed a tooling defect; corrected retry queued — 2026-12-24

First inspection run:
https://github.com/h94687820/DarkLab-port/actions/runs/51533428698

The workflow cloned the Epic source tag successfully:
- Source commit: `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`
- Sparse checkout completed.
- The checkout was approximately 35 MB and left approximately 86 GB free on the runner.

However, the source search did not actually run: the runner did not have `rg` (ripgrep) installed. The original command used `|| true`, which masked the missing-command error, and the workflow printed its completion marker anyway. Therefore this run is a successful checkout/job execution, but NOT a successful source analysis. Its empty reference output and empty Gradle-file listing must not be interpreted as evidence that UE 4.19 has no Java/Gradle references or Gradle build files.

Corrective change:
- Updated `.github/workflows/ue419-android-script-inspection.yml` in commit `6ce68de50d1b1954a8c9a70de1475569d87d2997`.
- Explicitly installs ripgrep and verifies its executable/version.
- Removes the error suppression from the source search.
- Requires a non-empty reference result before continuing.
- Prints matching references and relevant source excerpts from AndroidToolChain.cs, UEDeployAndroid.cs, UEBuildAndroid.cs, Gradle.tps, and AndroidOpenSourceProject.tps when present.

The push triggers a fresh inspection run. Its logs must be reviewed before drawing any compatibility conclusions. No full engine build or APK build was attempted. No game source, master, or PR #1 was modified.


## 27. UE 4.19 Android source inspection completed with real source matches — 2026-12-24

Corrected workflow run:
https://github.com/h94687820/DarkLab-port/actions/runs/51533537180

Job ID: `159265307837`
Runner: Ubuntu 22.04.5 LTS
Epic source ref: `4.19.0-release`
Source commit: `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`
Sparse source checkout: approximately 35 MB.
Free disk remaining after inspection: approximately 86 GB.

The corrected search installed ripgrep explicitly and completed. Actual source findings:

1. `AndroidToolChain.cs` reads the Android NDK path from the `NDKROOT` environment variable and throws a build error when it is absent.
2. The source explicitly uses legacy NDK layout paths, including `platforms/<api>/arch-arm`, `arch-arm64`, GCC 4.9 architecture toolchains, and GNU STL paths. This is consistent with the separately verified NDK r12b layout; it is not compatible by default with the modern runner NDKs inspected earlier.
3. `UEDeployAndroid.cs` reads the SDK from `ANDROID_HOME`, uses the SDK platforms directory, and validates the configured SDK API. The project's Android API 26 installation check therefore matches the source's environment-variable convention.
4. The Android Java Gradle TPS metadata explicitly identifies Gradle v3.5 (dated 2017-06-01). This is the engine's declared Android Gradle tool version.
5. The sparse source scan did not find a checked-in `gradle-wrapper.properties`, `gradle-wrapper.jar`, or `build.gradle` in the inspected engine checkout. Do not infer that the final generated project has no wrapper; Gradle project files may be generated during packaging.
6. The inspected UBT Android code handles SDK API selection and Android architectures, and Android targets are monolithic and require cooked data. This reinforces that a full APK build entails more than simply compiling the Android toolchain.

Important scope/remaining questions:
- The source-search log did not establish a direct `JAVA_HOME` lookup in the scanned Android UBT/deployment paths. JDK 8 is historically required by the UE 4.19 Android stack and has been installed/tested separately, but the precise script invocation/environment selection still needs a targeted check.
- Gradle 3.5 metadata is confirmed, but an actual Gradle 3.5 invocation against generated Android project files has not yet been tested.
- No full UE engine build, project build, cook, APK package, install, or device test has occurred.

Next:
Perform a bounded setup/compatibility preflight using the verified JDK 8, Android SDK API 26/Build Tools 26.0.2, and NDK r12b. Confirm environment wiring, inspect the exact generated Gradle project path/launcher behavior where feasible, and verify the engine's required host dependencies before allocating time to a full build. Keep the workflow within a strict timeout/disk guard and do not download/build the complete engine until this passes.

No game source, master, or PR #1 was modified. No paid service was used.


## 28. Combined Android toolchain preflight created and launched — 2026-12-24

A new bounded GitHub Actions workflow was added:
`.github/workflows/ue419-combined-android-toolchain.yml`

It checks out the Path A branch with Git LFS and combines the previously separate tool validations in one Ubuntu 22.04 runner:
- JDK 8 (Temurin) for legacy Gradle.
- JDK 17 temporarily for the current Android SDK command-line tools.
- Official Google NDK r12b download with the previously verified SHA-1.
- Android SDK API 26, Build Tools 26.0.2, and platform-tools using the previously verified command-line tools archive checksum.
- Gradle 3.5 executed under JDK 8.
- Environment variable wiring (`JAVA_HOME`, `ANDROID_HOME`, `NDKROOT`) and project API configuration checks.
- 35-minute job timeout; no full Unreal Engine build or APK packaging is attempted.

The first combined run is:
https://github.com/h94687820/DarkLab-port/actions/runs/51533865977

At report update time the job had started and was still checking out the project and restoring LFS. No combined toolchain result is claimed yet. A later report addendum must record its final outcome and any fixes.

A small workflow naming correction was committed after the first run was queued; the queued run uses the earlier otherwise-equivalent workflow revision. This is cosmetic only and does not change the toolchain test commands.

No source code, master branch, or PR #1 was changed. No paid resources were used.


## 29. Combined preflight failure diagnosed as an invalid NDK marker check; corrected retry launched — 2026-12-24

First combined run:
https://github.com/h94687820/DarkLab-port/actions/runs/51533865977
Job ID: `159266380161`
Outcome: failure in the final environment/configuration verification step only.

Verified successful steps in that run:
- Project checkout and Git LFS restoration.
- Runner/project asset check.
- Official NDK r12b download and checksum/layout checks.
- JDK 17 setup for current Android SDK command-line tools.
- Android SDK API 26 and Build Tools 26.0.2 installation and executable/file checks.
- JDK 8 setup.
- Gradle 3.5 successfully launched and reported JVM 1.8.0_514.

Exact failure cause:
The final step incorrectly required `$NDKROOT/AndroidVersion.txt`. That file was not established as a required marker for the downloaded NDK r12b package; the prior NDK validation had correctly verified the actual legacy compiler and sysroot paths. The shell exited at this unnecessary marker check before reaching the project INI assertions. This was a test-script defect, not evidence of a broken NDK or incompatible toolchain.

Correction:
Replaced the unsupported marker-file assertion with direct executable checks for the already verified ARMv7 and ARM64 GCC 4.9 compiler paths:
- `toolchains/arm-linux-androideabi-4.9/prebuilt/linux-x86_64/bin/arm-linux-androideabi-g++`
- `toolchains/aarch64-linux-android-4.9/prebuilt/linux-x86_64/bin/aarch64-linux-android-g++`

The project configuration checks remain:
- `SDKAPILevel=android-26`
- `NDKAPILevel=android-21`

Corrective workflow commit: `a44d66e6eea82a4fc06ff6ad1752f657072f7cb0`.
A new run was triggered by this workflow update. Its result must be inspected before claiming the combined preflight passed.

No Unreal Engine build, project build, cook, APK, device install, or Path A runtime test has occurred. No master/PR merge or paid resource usage.


## 30. Combined UE 4.19 Android toolchain preflight passed — 2026-12-24

Corrected run:
https://github.com/h94687820/DarkLab-port/actions/runs/51534146444
Job ID: `159267283486`
Workflow commit under test: `a44d66e6eea82a4fc06ff6ad1752f657072f7cb0`
Conclusion: `success`; all 10 main job steps passed.

Verified together in one Ubuntu 22.04.5 hosted runner:
- DarkLab project checkout and Git LFS assets present: `PROJECT_LFS_FILES_PRESENT=PASS`.
- Official NDK r12b legacy ARMv7 and ARM64 GCC 4.9 compiler paths executable: `NDK_R12B_LAYOUT=PASS`.
- Android SDK Platform API 26 and Build Tools 26.0.2 installed and checked: `ANDROID_SDK_API26=PASS`, `ANDROID_BUILD_TOOLS_26_0_2=PASS`.
- Temurin JDK 8 selected for legacy Gradle.
- Gradle 3.5 successfully executed on JDK 8: `GRADLE_3_5_ON_JDK8=PASS`.
- Project Android configuration matched exactly: `SDKAPILevel=android-26`, `NDKAPILevel=android-21`.
- Final marker: `COMBINED_UE419_ANDROID_TOOLCHAIN_PREFLIGHT=PASS`.

Interpretation:
The core legacy Android SDK/NDK/JDK/Gradle components can be downloaded, installed, and invoked together on the free Ubuntu 22.04 runner, and the project settings align with the tested SDK/NDK API levels. This removes the previous isolated-toolchain uncertainty.

Limitations remain:
- This is not proof that UE 4.19's SetupAndroid/CodeWorks integration accepts the environment.
- No UE 4.19 host engine build, UnrealBuildTool project build, cooking, Android packaging, APK artifact, installation, or device runtime test has yet been completed.
- The CodeWorks 1R6u1 availability/access issue remains unresolved; determine whether the engine scripts require it or can use the verified manually installed SDK/NDK before attempting a full build.
- Runner installations are ephemeral and are recreated for each workflow run.

No changes to project source, master, or PR #1; no paid services used.


## 31. UE 4.19 Linux host source inspection — initial findings and package verification in progress — 2026-12-24

Epic source inspected at tag `4.19.0-release`, peeled source commit `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`. The sparse checkout was approximately 38 MB; no full engine source or large third-party payload was downloaded.

Source files inspected include:
- `Engine/Build/BatchFiles/Linux/Setup.sh`
- `Engine/Build/BatchFiles/Linux/Build.sh`
- `Engine/Build/BatchFiles/Linux/GenerateProjectFiles.sh`
- Linux dependency scripts and UBT/AutomationTool source references.

Findings:
1. UE 4.19's Linux Setup.sh selects a legacy host dependency set by distro version. For Ubuntu versions outside its specifically enumerated older releases, it falls through to a default set that includes `clang-5.0`, `lld-5.0`, `mono-xbuild`, `mono-dmcs`, several Mono framework packages, and `build-essential`.
2. The script explicitly notes Clang 5.0 as the compiler family for the newer Ubuntu branch in this 2017-era source. Its documented Ubuntu 16.04 branch instead uses Clang 3.8. Ubuntu 22.04 is not an explicitly validated target in this old script.
3. Linux Build.sh compiles UnrealBuildTool with `xbuild` targeting .NET Framework v4.5, then runs UnrealBuildTool under Mono. A present `dotnet` command alone is not a replacement for this legacy build path.
4. Setup.sh enforces Mono major version >= 3 and, for GitHub source checkouts, invokes Linux GitDependencies.sh to fetch additional dependencies.
5. Initial runner command discovery found clang/clang++, gcc/g++, cmake, make, mono, dotnet, and perl, but no python2. This only records command presence, not compiler/runtime compatibility. The exact installed versions and availability of the old package names are being checked in a follow-up run.
6. Linux third-party source checkout was sparse and only exposed a small LibCxx header subtree at the inspected depth; this does not mean the full third-party dependency set is present.
7. A first attempt to extend the inspection workflow produced malformed YAML/shell content and GitHub rejected that workflow revision before a job was created. The workflow was rewritten cleanly; no engine/project source was changed by that failure.

Current corrected package/dependency inspection run:
https://github.com/h94687820/DarkLab-port/actions/runs/51534759196
Job ID: `159269281736`
At the time of this report update the job was still in progress. Do not treat package availability or the final host compatibility verdict as established until its logs are checked.

No full engine setup, third-party dependency download, engine compilation, project build, cook, APK packaging, or device test has been attempted. No paid services used; master and PR #1 remain untouched.


## 32. Ubuntu 22.04 host package compatibility checked — 2026-12-24

Corrected inspection run:
https://github.com/h94687820/DarkLab-port/actions/runs/51534759196
Job ID: `159269281736`
Outcome: success; source checkout and package inspection completed.

Actual Ubuntu 22.04 runner versions/commands:
- Clang/Clang++: Ubuntu Clang 14.0.0.
- GCC/G++: Ubuntu GCC 11.4.0.
- Mono: 6.12.0.200.
- `xbuild`, `resgen`, and `resgen2` are present.
- `cmake`, `make`, `dotnet`, and `perl` are present.
- Python 2 command is absent; Python 3 is present.
- The runner has approximately 86 GB free disk and 14 GiB available RAM at inspection time.

Critical package finding:
- Epic UE 4.19 Setup.sh's default branch for modern Ubuntu explicitly asks for `clang-5.0` and `lld-5.0`.
- On this Ubuntu 22.04 runner, apt-cache reports `clang-5.0` Installed none and Candidate none. `lld-5.0` likewise has no available candidate in the configured repositories.
- `mono-xbuild`, `mono-devel`, and `build-essential` are installed/available.
- Therefore, running UE 4.19 Setup.sh unchanged on this runner is expected to fail at the obsolete Clang/LLD package install, even though modern Clang 14 and Mono 6.12 commands exist. This is a compatibility obstacle, not yet proof that UE 4.19 cannot build on Ubuntu 22.04 with a separately provisioned compatible compiler/toolchain.

Build path confirmed from source:
- Linux Build.sh invokes `xbuild` for UnrealBuildTool with target framework v4.5 and then launches UBT under Mono.
- Setup.sh checks Mono major version >=3 and invokes GitDependencies.sh for GitHub source checkouts.
- GitDependencies.sh invokes `Engine/Binaries/DotNET/GitDependencies.exe` under Mono.
- UpdateDeps.sh warns that it runs destructive `git clean -xfd` over dependency directories and should not be run blindly on a working project tree. No such cleanup was executed.

Next investigation:
Inspect the Epic dependency manifest and Linux SDK/toolchain metadata (including the expected `v11_clang-5.0.0-centos7` toolchain) to determine exactly which host compiler binaries are needed, what GitDependencies downloads, and whether the Android-only packaging route can avoid building a Linux editor target. Do not run GitDependencies or Setup.sh yet.

No engine/project source changes, no third-party dependency downloads, no full build, no APK, and no paid services.


## 33. Epic UE 4.19 dependency manifest and Android build-path inspection — 2026-12-24

Successful corrected inspection run:
https://github.com/h94687820/DarkLab-port/actions/runs/51534987975
Job ID: `159270021235`
Result: `success`.
Epic source tag: `4.19.0-release`, commit `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`.

New verified findings:
1. `Engine/Build/Commit.gitdeps.xml` exists. Its manifest declares BaseUrl `http://cdn.unrealengine.com/dependencies`; 417 `<File Name=...>` entries were present in the inspected manifest output. The entries include .NET tools, Linux binaries (including UnrealPak and CEF subprocess), Mac binaries, Windows runtime payloads and other platform-specific files. The manifest records hashes but not payload sizes in these entries. Therefore, a full GitDependencies run may fetch a broad cross-platform payload; we must not assume it is small or Android-only.
2. `Engine/Build/BatchFiles/Linux/GitDependencies.sh` runs `mono Engine/Binaries/DotNET/GitDependencies.exe`. It may retry if Mono crashes. The tool executable itself is part of the dependency/bootstrap path and was not executed in this inspection.
3. `UpdateDeps.sh` explicitly performs destructive `git clean -xfd` operations over Engine/Binaries, Engine/Source/ThirdParty, Engine/Content, Engine/Extras, Templates and other directories after user confirmation. It was not run. Never run this against the DarkLab project checkout; keep engine dependencies in a separate clean engine checkout.
4. Linux UBT's `LinuxToolChain` chooses the native Clang/GCC paths when building a Linux target. This is distinct from Android cross-compilation, whose Android UBT path obtains the NDK from `NDKROOT`. The inspected Android UBT source uses NDK legacy sysroot paths and conditionally checks Vulkan headers; the project config currently has Vulkan disabled.
5. Android AutomationTool source constructs APK output under the project's `Binaries/Android` directory (or staging directory for prebuilt mode). This confirms the packaging layer is AutomationTool-based, but does not yet prove that Linux host binaries or all engine GitDependencies can be skipped.
6. No dependency payloads were downloaded by this inspection; it checked source/manifests only. The sparse engine source checkout remained small and ephemeral.

Implication:
There may be a path to avoid building the Linux Editor target and use Android NDK directly for the game's Android target, but we must still establish which prebuilt host tools and third-party payloads are required by UBT, AutomationTool, UnrealPak, shader cooking, and Android packaging. The current 146 GB runner disk with roughly 86 GB free is not enough justification to download an unknown manifest payload blindly.

Next bounded task:
Inspect the GitDependencies program's filtering/command-line capabilities and trace Android packaging's actual dependencies (UBT, UHT, AutomationTool, UnrealPak, cooker/shader tools). Then estimate a selective dependency plan. Do not execute GitDependencies, Setup.sh, UpdateDeps.sh, compile UE, or download the full manifest yet.

No full engine checkout, no large third-party download, no engine/project compilation, no APK, no device test, no paid resources. Master and PR #1 unchanged.


## 34. Android packaging dependency trace launched — 2026-12-24

Added workflow:
`.github/workflows/ue419-android-dependency-trace.yml`
Commits:
- `6540403dc16177c62fc110eda26f4617d8640a98` — workflow added.
- `562f5c6e07677d853d826b03a4931b77227af267` — trigger update.

Run:
https://github.com/h94687820/DarkLab-port/actions/runs/51535285505
At report update: queued. This is a source-inspection-only job. It sparse-checks out engine build scripts and Programs source, searches GitDependencies implementation for selective include/exclude/platform filters, and traces Android UBT/AutomationTool references to required host tools and packaging binaries.

No GitDependencies execution, engine binary payload download, source compilation, or project build is included. Results must be inspected before choosing a dependency download strategy.


## 35. UE 4.19 GitDependencies filtering and Android packaging trace — 2026-12-24

Successful run:
https://github.com/h94687820/DarkLab-port/actions/runs/51535285505
Job ID: `159270982994`
Result: `UE419_ANDROID_DEPENDENCY_TRACE_COMPLETE`.

New source-level findings:
1. `Engine/Source/Programs/GitDependencies/Program.cs` explicitly supports `--include=<folder>` and `--exclude=<folder>`; it also reads `UE4_GITDEPS_ARGS`. This gives us a supported filtering mechanism rather than editing Epic's downloader.
2. The tool has platform-dependent default exclusions and then allows explicit include/exclude rules to modify the exclusion set. We have not yet established the exact safe folder set for this Android-on-Linux build; inspect the complete conditions before using it.
3. GitDependencies discovers manifests under `Build` and plugin `Build` folders, filters manifest file paths, and constructs a working dependency manifest. Excluding a folder is not equivalent to deleting it from the source tree.
4. Android AutomationTool uses `ANDROID_HOME` for Android SDK tools; the source explicitly locates `aapt` under SDK build-tools and uses Android platform tools such as adb. Our previously verified SDK API 26 / Build Tools 26.0.2 / platform-tools satisfy the presence checks inspected so far.
5. The inspection confirms the Android automation path stages/package outputs, but did not run UBT, AutomationTool, cook, shader compilation, UnrealPak, or APK packaging. We cannot yet claim Linux Editor build is avoidable.
6. This trace inspected source only. No GitDependencies payloads or engine dependencies were downloaded; no engine/project build or APK was attempted.

Next:
Run a narrow source/manifest analysis to print the exact platform-default exclusion conditions, matching semantics, and manifest file counts grouped by top-level folder. Use that evidence to propose a conservative include/exclude plan. Do not run the downloader until the proposed set is reviewed against required host tools and plugin manifests.

No changes to master or PR #1. No paid services.


## 36. Exact GitDependencies filtering semantics and manifest inventory — 2026-12-24

Successful run:
https://github.com/h94687820/DarkLab-port/actions/runs/51535521614
Job ID: `159271742390`
Final marker: `UE419_GITDEPS_FILTER_ANALYSIS_COMPLETE`.

Correction to section 33:
- The earlier count of 417 entries was based on an incomplete log extraction and is incorrect. The full XML parser in this run counted **36,764 File entries** in `Engine/Build/Commit.gitdeps.xml`. This corrected count supersedes the earlier 417 figure.

Manifest inventory:
- `Engine`: 35,694 files.
- `Samples`: 526 files.
- `Templates`: 517 files.
- `FeaturePacks`: 26 files.
- `.tgitconfig`: 1 file.
- Root BaseUrl: `http://cdn.unrealengine.com/dependencies`.
- Manifest Blob records include individual payload Size and pack metadata, so a full dry-run/manifest calculation can estimate exact missing bytes before any download.

Verified GitDependencies behavior on Linux:
1. Unless `--all` is passed, default excluded folders include `Win32`, `Win64`, and `Mac`.
2. It excludes `Android` only when environment variable `NDKROOT` is absent. **Therefore NDK r12b must be downloaded/extracted and NDKROOT set before running GitDependencies**, or Android binaries would be silently excluded by default.
3. On Linux, the code does not add `Linux` to the default exclusion list. Linux host dependencies are therefore retained by default.
4. `--include=X` removes that folder from the exclusion set; `--exclude=X` adds a folder. Folder matching is case-insensitive and matches folder names in path segments; leading slash makes a rooted prefix match.
5. `--dry-run` is a supported switch. This is the next safe validation: it should list outdated/missing dependencies without downloading them.
6. The downloader's `IgnoreFile` patterns support ordered include/exclude rules, with `!pattern` re-inclusion semantics.
7. The manifest has only one discovered `.gitdeps.xml` in the inspected engine checkout: `Engine/Build/Commit.gitdeps.xml`.

Next bounded task:
- Determine the correct way to build/run the GitDependencies utility from this source tag on the free Ubuntu runner.
- Download and verify official NDK r12b in the same ephemeral job, set `NDKROOT`, then run GitDependencies in `--dry-run` mode only.
- Capture exact missing file count and estimated bytes, without downloading the dependency payloads.
- Do not use `--all`; do not run Setup.sh or UpdateDeps.sh; no full dependency download yet.

No changes to master or PR #1. No paid services, engine build, APK, or device test.


## 37. Safe GitDependencies dry-run launched — 2026-12-24

Workflow:
`.github/workflows/ue419-gitdeps-dry-run.yml`
Commits:
- `87278f19dba3294606820c1ce751a5c87cbf4c2e` — workflow added.
- `84ecd2707e07e2f9dca0f31ad4d64890660c8b82` — trigger commit.

Run:
https://github.com/h94687820/DarkLab-port/actions/runs/51535742646
Initial status: queued.

This job is designed to:
1. Download the previously checksum-verified official NDK r12b archive and set `NDKROOT` before invoking GitDependencies, so Android dependencies are not excluded by Epic's default filter.
2. Install Mono/xbuild and compile the GitDependencies utility from the exact UE 4.19 source.
3. Run only the supported `--dry-run` option against the source checkout.
4. Capture the missing/outdated file list and any available byte/count summary.
5. Download no Epic dependency payloads.

Safety: it does not run `Setup.sh`, `UpdateDeps.sh`, `--all`, or the real downloader. No engine build, APK, or paid resources. If the source project cannot be built or the dry-run cannot enumerate dependencies, inspect and correct the procedure before attempting any actual download.


## 38. GitDependencies dry-run build failure and sparse-checkout correction — 2026-12-24

Run:
https://github.com/h94687820/DarkLab-port/actions/runs/51535742646
Job ID: `159272453759`.

Observed result:
1. Official NDK r12b download and SHA-1 verification passed; both legacy ARMv7 and ARM64 GCC 4.9 compiler paths were present.
2. Mono and xbuild were available; the GitDependencies project file was found and xbuild began compiling it.
3. Compilation stopped because the sparse checkout omitted the shared source file `Engine/Source/Programs/DotNETCommon/MetaData.cs`, referenced by `GitDependencies.csproj`.
4. This is a checkout-scope/configuration error, not evidence of an NDK incompatibility or GitDependencies source/compiler failure. The utility did not finish building and the dry-run did not execute. No Epic dependency payloads were downloaded.

Correction applied:
- Updated `.github/workflows/ue419-gitdeps-dry-run.yml` to include `Engine/Source/Programs/DotNETCommon` in the sparse-checkout paths.
- Workflow update commit: `8d50afc008e7d0b478986562de3e896bdeed5648`.
- The push should trigger a fresh run. Inspect the next run before making further changes.

Safety remains unchanged: NDK is verified, GitDependencies is intended to run with `--dry-run` only, and no `Setup.sh`, `UpdateDeps.sh`, `--all`, or real dependency download is authorized. No engine build, APK, or device test has occurred. Master and PR #1 remain untouched; no paid services.


## 39. GitDependencies utility built and safe dry-run completed — 2026-12-24

Successful run:
https://github.com/h94687820/DarkLab-port/actions/runs/51535980267
Job ID: `159273241643`.
Final marker: `RESULT=UE419_GITDEPENDENCIES_DRY_RUN_COMPLETE`.

Verified:
1. The official Google NDK r12b archive downloaded and SHA-1 matched the previously verified value `170a119bfa0f0ce5dc932405eaa3a7cc61b27694`; legacy ARMv7 and ARM64 GCC 4.9 compiler paths passed.
2. Mono 6.12 and xbuild compiled the UE 4.19 `GitDependencies.csproj` successfully. The output executable was found at `Engine/Source/Programs/GitDependencies/obj/Development/GitDependencies.exe`.
3. The executable's help output confirmed the supported `--dry-run`, `--include`, `--exclude`, and `--root` options.
4. GitDependencies ran with `NDKROOT` set and `--dry-run`; exit code was 0. The log ended with `No dependency payload was downloaded by --dry-run.` and the success marker.
5. The dry-run log contained 29,096 `Add Engine/...` lines representing 28,694 unique paths. Of these paths, 1,366 contain an `/Android/` segment, 836 contain `/Linux/`, and 7,274 contain `/ThirdParty/`. These are path counts, not byte totals.
6. The log's Add entries include content, editor resources, third-party libraries, Android/Linux binaries, and other engine assets. The count must not be interpreted as an exact Android-only download requirement or as a measured download size.

Important limitations / interpretation:
- This run used a sparse checkout limited to GitDependencies, DotNETCommon, and Engine/Build. It therefore does not yet prove the exact missing-payload set against a complete UE 4.19 source checkout. The 28,694 unique paths are the utility's dry-run output under this sparse-checkout condition.
- The job did not calculate a reliable aggregate byte total. Although the dependency manifest contains Blob size metadata, we must parse the effective filtered manifest and sum only the relevant entries before authorizing any real download.
- No Epic dependency payload was downloaded; NDK r12b was downloaded only to the ephemeral runner and was not saved as a repository asset.
- The dry-run success proves the utility can build and enumerate in this environment, not that SetupAndroid, UBT, cooking, packaging, or APK creation works.

Next safe task:
Inspect GitDependencies' effective manifest/filter code and the manifest Blob metadata, then compute a conservative Android-on-Linux dependency inventory and exact total bytes without downloading payloads. Include any required Linux host tools and Android ARMv7/ARM64 libraries; do not blindly download the full 28,694-path set. Do not run `Setup.sh`, `UpdateDeps.sh`, `--all`, or the real downloader until the filtered list and size are reviewed.

Safety: no paid runner, no changes to master, PR #1 remains unmerged, no engine build/APK/device test yet.


## 40. Full-source dependency dry-run inventory launched — 2026-12-24

Reason for the second dry-run:
- Section 39's first successful dry-run used a sparse checkout containing only GitDependencies, DotNETCommon, and Engine/Build. Therefore many manifest paths outside those folders appeared absent simply because the source files had not been checked out. The 28,694 unique Add paths from that run are not a reliable missing-payload list and must not be used as a download plan.

New workflow:
`.github/workflows/ue419-gitdeps-full-source-inventory.yml`
Commit: `446ba6bf3fcba8a33ee58a639026db143e6d51b1`.
Run:
https://github.com/h94687820/DarkLab-port/actions/runs/51536324899

The workflow is designed to:
1. Clone the exact Epic `4.19.0-release` source using the existing secret without exposing credentials.
2. Expand the checkout from the minimal sparse paths to the complete tracked source tree. Git LFS smudging remains disabled.
3. Download and checksum-verify official NDK r12b, set `NDKROOT`, and compile GitDependencies.
4. Run GitDependencies in `--dry-run` mode only against the complete source checkout.
5. Capture Add path counts, inspect the manifest XML schema, and record source implementation anchors to support a later accurate byte calculation.

Current state at report update: workflow queued; results not yet available.

Safety: no Epic GitDependencies payload download, no Setup.sh, no UpdateDeps.sh, no --all, no paid runner, no full engine build, no APK. Master and PR #1 remain untouched.

## 41. Complete-source GitDependencies dry-run succeeded; size parser corrected — 2026-12-24

Successful full-source run:
https://github.com/h94687820/DarkLab-port/actions/runs/51536324899
Job ID: `159274388648`
Workflow commit: `446ba6bf3fcba8a33ee58a639026db143e6d51b1`
Final marker: `RESULT=UE419_FULL_SOURCE_DRY_RUN_COMPLETE`.

Verified results:
1. The Epic `4.19.0-release` source checkout was expanded from sparse checkout to the complete tracked source tree. Working-tree size: **1,189,698,623 bytes (reported by du as 1.4G)**.
2. The official Google NDK r12b archive passed its SHA-1 check; NDKROOT was set before GitDependencies ran.
3. Mono/xbuild successfully compiled the GitDependencies utility.
4. GitDependencies completed `--dry-run` with exit code 0. It reported the expected platform defaults: excluding Win32, Win64, and Mac.
5. Manifest structure was confirmed: `Files` entries map names to hashes; `Blobs` records carry logical sizes and pack hashes; `Packs` records carry compressed sizes and remote paths.
6. No Epic dependency payload was downloaded. Only the ephemeral source checkout, official NDK r12b, and build tooling were used.

Parser correction:
- The first workflow parser incorrectly matched only paths beginning `Engine/`; GitDependencies output also includes root-level `.tgitconfig`, `FeaturePacks/`, `Samples/`, and `Templates/`. Its displayed zero count was therefore invalid.
- The raw job log was independently inspected: it contains **29,918 unique Add paths** (including the root-level entries); 1,356 paths contain an `/Android/` segment, 800 contain `/Linux/`, and 9,142 contain `/ThirdParty/`. These are category/path counts, not download-size totals.
- The inventory workflow was corrected in commit `70d23994a44796f6d0a0fb230b008eed236cb6da` to map all dry-run paths to manifest File/Blob/Pack records, count unique blobs and packs, and calculate both logical bytes and compressed network bytes. The corrected run is required before using any size estimate.

Safety and limits:
- Do not use the raw 29,918 count as a download plan.
- Do not run the real downloader, `Setup.sh`, `UpdateDeps.sh`, or `--all` until the corrected path-to-manifest mapping and pack-size totals are checked.
- This remains an inventory-only result; no UE engine build, DarkLab project build, cook, APK, installation, or phone test has occurred.
- No paid service used; `master` remains unchanged and PR #1 remains unmerged.

## 42. Full-source inventory parser timestamp issue — 2026-12-24

The corrected inventory workflow completed successfully at the GitHub Actions level:
https://github.com/h94687820/DarkLab-port/actions/runs/51536728402
Job ID: `159275677099`.

However, inspection of the raw log showed that GitHub Actions prefixes each output line with a timestamp. The inventory parser anchored its regular expression at the beginning of the line, so it failed to recognize the `Add ...` records and incorrectly printed zero paths and zero bytes. **Those zero totals are invalid and must not be used.**

The raw log confirms the dry-run output itself is present, with lines such as `Add .tgitconfig` and `Add Engine/Binaries/DotNET/AgentInterface.dll`. The dry-run still completed with exit code 0 and did not download Epic dependency payloads.

Correction:
- Updated the parser to search for the `Add ` token after the timestamp prefix rather than requiring it at column zero.
- Workflow fix commit: `4386f683eb9c753d19b8a777305fb9f4902a404f`.
- A new run is triggered by this workflow change. Its parsed path/blob/pack counts must be inspected before reporting any dependency size.

Safety unchanged: no actual Epic dependency downloads, no Setup.sh, no UpdateDeps.sh, no --all, no engine/project build, no APK, and no device test. Master and PR #1 remain untouched; no paid services.

### Section 42 follow-up — parser expression repaired

The first timestamp-aware parser edit produced a malformed Python regex line in the workflow, so GitHub Actions rejected that workflow revision before creating a job. This was a workflow-script syntax issue; no dependency operation ran.

Replaced the regex with simpler parsing that removes ANSI formatting and extracts the path after the literal ` Add ` marker. Corrective commit:
`241f0c68c165fd1be985e4ebde46cd030f36d799`.

A new inventory run should now be triggered. The previous zero totals remain invalid. No Epic dependency payloads were downloaded.

### Section 42 follow-up — clean workflow rewrite

Inspection of the failed workflow file showed stale duplicated Python fragments left behind by the earlier partial text replacement. The job failed before any runner job was created; this was a workflow-file construction error, not an Unreal Engine or GitDependencies failure.

Rewrote the workflow file cleanly in commit `88dcf19544a4bf3ca559f709e1c9976c7b9ba397`. The inventory now parses the raw `tee` output using a simple anchored `Add <path>` expression, which also includes root-level entries such as `.tgitconfig`, then maps paths to manifest File/Blob/Pack records and calculates unique compressed pack bytes. The run is still dry-run only and must not download Epic dependency payloads.

### Section 42 follow-up — runner succeeded; inventory parser still needed correction

Run `51538934637` completed successfully on Ubuntu 22.04.5. It checked out the full UE 4.19 source tree (about 1.19 GB on disk), verified the official NDK r12b checksum, built GitDependencies with Mono/xbuild, and completed the full-source `--dry-run` with exit code 0. No Epic dependency payloads were downloaded.

The size-inventory stage did **not** produce valid totals: its regular expression was over-escaped and matched zero `Add` lines, even though the raw dry-run log clearly contains thousands. The workflow's final PASS marker therefore only reflects the current script's flawed assertion (zero unmatched paths is vacuously true), and must not be treated as an inventory success.

Corrected the parser to match the literal `Add ` prefix in commit `063b594f05b56521943fd2cd1e7932a5a390eff8`. A new run must verify a nonzero path count and complete File/Blob/Pack mapping before any dependency download is considered. This remains a dry-run-only process.

### Section 42 follow-up — parser line serialization defect

The first parser correction was serialized with a truncated Python line, so GitHub rejected the workflow before creating a job (`51539223161`, no jobs). Replaced the entire parser line rather than applying a substring replacement in commit `9d2fefc731b1f77268a2f73f816cba9b6661b510`. The corrected line is anchored to the literal `Add ` prefix. Awaiting the next run; no dependency payload downloads have occurred.

### Section 42 follow-up — root cause of repeated pre-run failures

The latest failed workflow was inspected directly. The parser line itself was valid, but stale duplicated Python code remained appended after the workflow's final shell commands (outside the `run: |` block). This made the YAML invalid, so GitHub created no inventory job. The associated Free Runner check was cancelled and is not the inventory result.

Removed the duplicated trailing block and retained the complete workflow through its final result marker in commit `1876c734451881b31dfb5f9112d1d0b30d6d5b3c`. This is a structural YAML repair; the next run must still prove the inventory parser returns a nonzero path count and maps all required manifest records. No Epic dependency payloads were downloaded.


## 43. Full-source GitDependencies inventory successfully parsed — 2026-12-24

Successful run:
https://github.com/h94687820/DarkLab-port/actions/runs/51539486096
Job ID: `159284677008`
Workflow commit: `1876c734451881b31dfb5f9112d1d0b30d6d5b3c`
Final markers:
- `RESULT=FULL_SOURCE_DEPENDENCY_SIZE_INVENTORY_PASS`
- `RESULT=UE419_FULL_SOURCE_DRY_RUN_COMPLETE`

The workflow YAML now parses and the inventory job completed successfully on Ubuntu 22.04.5. The complete Epic UE 4.19.0-release tracked source checkout was present (1,189,698,525 bytes, reported as 1.4G). Official Google NDK r12b was downloaded to the ephemeral runner and its SHA-1 matched the verified value `170a119bfa0f0ce5dc932405eaa3a7cc61b27694`. Mono/xbuild compiled GitDependencies, and the full-source `--dry-run` exited 0.

Corrected, nonzero inventory:
- Unique Add paths: **29,916**.
- Manifest-matched paths: **29,916**; unmatched: **0**.
- Unique required Blob records: **19,873**; missing Blob records: **0**.
- Unique required Packs: **1,906**; missing Pack records: **0**.
- Logical Blob bytes: **16,750,692,145 bytes (15.6 GiB)**.
- Required compressed Pack bytes: **5,863,244,144 bytes (5.461 GiB)**.
- Required uncompressed Pack bytes: **17,178,843,193 bytes**.
- Path categories: Android segment **1,275**, Linux segment **698**, ThirdParty segment **7,024**.
- Top-level paths: Engine 28,846; Samples 526; Templates 517; FeaturePacks 26; .tgitconfig 1.

This is a complete-source inventory of GitDependencies' current Linux dry-run selection (which excludes Win32, Win64, and Mac). It is **not** an Android-only download estimate: path categories overlap, and the 5.461 GiB compressed total includes all selected paths, including engine/editor/host and other assets. The Android-on-Linux subset still needs to be isolated and checked against the actual UBT/UAT/cook/package requirements before choosing any download plan.

No Epic GitDependencies payload packs were downloaded. NDK r12b and build tools existed only on the ephemeral runner. No Setup.sh, UpdateDeps.sh, --all, real GitDependencies downloader, engine compilation, project build, cook, APK packaging, installation, or phone test was performed. No paid service was used; master remains unchanged and PR #1 remains unmerged.

Next safe task: derive a conservative Android-on-Linux dependency subset from the successful inventory and source/build-tool requirements, then calculate its exact pack total. Do not start actual dependency downloads until that subset and resource budget are reviewed.


## 44. Controlled real GitDependencies acquisition workflow created — 2026-12-24

Created workflow:
`.github/workflows/ue419-gitdeps-acquire.yml`
Commit: `5a4262981fb59d0e6b1bdad1afd5864afe8f4859`
Branch: `ci/free-runner-preflight`.

Purpose:
- Repeat the verified full-source checkout on Ubuntu 22.04.
- Install the checksum-verified official NDK r12b and set NDKROOT before GitDependencies.
- Build GitDependencies from the exact UE 4.19 source with Mono/xbuild.
- Run the real GitDependencies acquisition command (without `--dry-run`) to fetch the exact Linux-default dependency set, including Android dependencies because NDKROOT is set.
- Record post-download disk usage and basic Android/Linux dependency-folder presence.
- Preserve the acquisition log as a short-retention Actions artifact.

The prior full-source dry-run estimated 5,863,244,144 compressed bytes (5.461 GiB), representing the current Linux-default selection, not an Android-only subset. The runner previously showed roughly 85–90 GB free. The new job has a 150-minute timeout and performs no engine build or APK packaging yet.

Important: this is the first workflow authorized to perform the real Epic dependency payload download. It does not run Setup.sh, UpdateDeps.sh, or --all. It does not modify master or PR #1, and it uses no paid runner. Since GitHub-hosted runners are ephemeral, the downloaded tree exists only during this job; the run's actual conclusion and post-download disk figures must be checked before planning the engine build. The workflow is triggered by its commit; no download success is claimed at report time.


## 45. Real GitDependencies acquisition blocked by Epic CDN HTTP 403 — 2026-12-24

Run:
https://github.com/h94687820/DarkLab-port/actions/runs/51540665461
Job ID: `159288555517`.
Workflow commit: `5a4262981fb59d0e6b1bdad1afd5864afe8f4859`.
Conclusion: **failure**.

Verified sequence:
1. Authenticated checkout of Epic `4.19.0-release` succeeded; the runner reached commit `8e4560b`.
2. Runner began with approximately 85 GB free disk and 14 GiB available RAM.
3. Official NDK r12b downloaded and its SHA-1 matched `170a119bfa0f0ce5dc932405eaa3a7cc61b27694`.
4. Mono/xbuild successfully compiled the UE 4.19 GitDependencies utility.
5. GitDependencies started processing the expected 29,916 paths, with NDKROOT set and Linux defaults excluding Win32, Win64, and Mac.
6. The first dependency payload request to `http://cdn.unrealengine.com/dependencies/...` returned **HTTP 403 Forbidden**. GitDependencies exited with code 1 immediately. No evidence of any dependency pack being downloaded; the job did not reach post-download disk verification.

Diagnosis:
- This is a remote CDN access/authorization/transport rejection, not a local disk-capacity, NDK, Mono, xbuild, or GitDependencies compilation failure.
- The inventory's 5.461 GiB compressed estimate remains an estimate only; the dependency payloads have not been acquired.
- The job's source checkout, NDK, and build tools were ephemeral and were discarded with the runner.

Next diagnostic step:
- Test the same exact CDN object URL using HTTP and HTTPS from a fresh free runner, recording only HTTP status/headers (no credentials or tokens).
- Inspect whether the UE 4.19 GitDependencies manifest BaseUrl can be safely overridden in the temporary checkout. Do not change the tracked source or report a successful acquisition unless actual payload files pass hash/size verification.
- If HTTPS is accepted, test a controlled one-object fetch before retrying the full 5.461 GiB plan. If both schemes return 403, stop repeated downloads and investigate official Epic access/support or a documented alternative source; do not seek unauthorized mirrors or bypasses.

No dependency payloads acquired, no engine build, project build, cook, APK, installation, or phone test. No paid service used. `master` remains unchanged and PR #1 remains unmerged.


## 46. Epic CDN protocol comparison — HTTP and HTTPS both return 403 — 2026-12-24

Diagnostic workflow:
https://github.com/h94687820/DarkLab-port/actions/runs/51541353705
Job ID: `159290802054`, conclusion success (the diagnostic completed successfully).

The workflow sent a one-byte Range GET to the exact dependency object URL that failed in section 45, using both schemes:
- HTTP: `403`, 263-byte response, final URL remained on `cdn.unrealengine.com`.
- HTTPS: `403`, 263-byte response, final URL remained on `cdn.unrealengine.com`.
- HTTPS CDN root: `403`.

Conclusion:
- Switching HTTP to HTTPS does not solve the access denial.
- The denial is not specific to the one dependency object because the CDN root also returns 403.
- No dependency payload bytes were acquired (the 263 bytes are the small error response, not a pack).
- This points to CDN-level access/policy/availability or edge rejection from the GitHub-hosted runner. It does not establish that the user's Epic GitHub source access is invalid; authenticated Epic Git checkout had already succeeded.

Next steps:
1. Inspect the 263-byte response body and response headers to identify whether the denial is generated by the CDN/WAF and whether it carries a useful request/error identifier. Do not include credentials.
2. Inspect the UE 4.19 GitDependencies implementation and official historical manifests for a documented alternate official base URL or supported override. Do not invent alternate hosts.
3. If no documented alternative exists, stop repeated CDN retries and seek an authorized Epic/NVIDIA support or archival distribution route. Do not use unauthorized mirrors or attempt to bypass access controls.

No payload packs, engine build, project build, cook, APK, install, or device test. No paid service used; `master` unchanged.


## 47. CDN denial body identified; source-inspection substep had a separate auth-header bug — 2026-12-24

Runs:
- https://github.com/h94687820/DarkLab-port/actions/runs/51541481466
- https://github.com/h94687820/DarkLab-port/actions/runs/51541494822
- https://github.com/h94687820/DarkLab-port/actions/runs/51541504683

Verified CDN response:
- HTTP status: `403 Forbidden`.
- Server: `AmazonS3`; `X-Cache: Error from cloudfront`; `Via` identifies CloudFront.
- Response XML: `<Code>AccessDenied</Code><Message>Access Denied</Message>`.
- The response is an origin/CDN access denial, not a TLS/protocol error and not an HTTP-to-HTTPS redirect issue.
- Request IDs were recorded in the private Actions logs for support correlation; they are not authentication secrets.

Important diagnostic limitation:
- The first two diagnostic runs had no UE_SOURCE_TOKEN environment variable in the step; the authenticated source inspection therefore failed.
- The third run received the secret but the generated shell command incorrectly escaped the printf format/arguments, so the Basic auth header was malformed and Epic Git clone failed with a noninteractive username prompt. The secret value was not printed.
- Therefore these runs establish the CDN AccessDenied response but do not yet establish whether GitDependencies exposes a supported base URL override or whether an official alternate host exists.

Correction planned:
- Build the Basic auth value in a separate shell variable using `printf '%s' "x-access-token:$UE_SOURCE_TOKEN" | base64 -w0`, without printing it, then pass it to git via `http.extraheader`.
- Re-run source inspection and examine the actual GitDependencies source for supported URL override mechanisms. Do not change source or retry payload acquisition until this is verified.

No Epic dependency packs acquired; no engine build, project build, cook, APK, installation, or phone test. No paid service used; `master` unchanged.


## 48. Corrected authenticated Epic source-inspection probe queued — 2026-12-24

The CDN response body from section 47 confirms Amazon S3 `AccessDenied` delivered through CloudFront. The first source-inspection attempt then failed separately because its shell-generated Basic authentication header was incorrectly escaped. The diagnostic did not expose the PAT value.

Corrective change:
- Updated `.github/workflows/ue419-cdn-denial-details.yml` to create the Base64 Basic-auth value in a separate shell variable using `printf '%s' "x-access-token:$UE_SOURCE_TOKEN" | base64 -w0`, then pass it to Git through `http.extraheader`.
- The token remains a GitHub Actions secret and is not echoed or written to the report.
- Corrected workflow commit: `f763a2ab2c4f5d0fd63a44dccdbb9b032ca61cc5`.
- Diagnostic run queued: https://github.com/h94687820/DarkLab-port/actions/runs/51541639316.

Awaiting result. This probe is only for reading the Epic source implementation and checking documented URL configuration; it does not retry dependency downloads or alter the engine source. No dependency payloads acquired, no build or APK test, no paid service; `master` unchanged.


## 49. Authenticated Epic source inspection succeeded; BaseUrl is manifest-driven — 2026-12-24

Run: https://github.com/h94687820/DarkLab-port/actions/runs/51541639316
Job: `159291743179` — completed successfully.

Verified:
- The corrected Basic-auth header works; the runner cloned the private Epic `4.19.0-release` source at peeled commit `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`.
- The same probe independently reconfirmed that the CDN object still returns HTTP 403 and the S3 XML body `AccessDenied` via CloudFront.
- `Engine/Build/Commit.gitdeps.xml` declares `BaseUrl="http://cdn.unrealengine.com/dependencies"`.
- `Engine/Source/Programs/GitDependencies/Program.cs` constructs each pack URL at line 912 from `RequiredPack.Manifest.BaseUrl`, `RemotePath`, and `Hash`.
- The source grep did not yet establish whether the manifest BaseUrl can be overridden by a supported command-line argument, environment variable, or alternate official configuration. Do not assume such an override exists.

Next diagnostic:
- Inspect the argument parser, manifest loading, and dependency manifest classes for any documented/supported BaseUrl override or alternate host mechanism.
- If no supported override exists, do not patch URLs to an unverified mirror. Identify an Epic-supported route or ask for a sanctioned dependency archive/access method.

No dependency packs downloaded; no engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged.


## 50. Expanded source inspection queued — 2026-12-24

- Updated `.github/workflows/ue419-cdn-denial-details.yml` to inspect GitDependencies command-line parsing, manifest loading, and all source references to `BaseUrl` / `BaseURL` / `baseurl`.
- Workflow commit: `7ac59dc39874a7bfde462411948686331f695985`.
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51541797764 (queued at report update).
- This remains read-only source inspection; no dependency download, engine modification, or paid resource.


## 51. GitDependencies URL override investigation completed — 2026-12-24

Run: https://github.com/h94687820/DarkLab-port/actions/runs/51541797764
Job: `159292276365` — completed successfully.

Source findings from the authenticated Epic `4.19.0-release` checkout:
- The argument parser supports thread count, retry count, dry-run, cache, include/exclude filters, proxy, and overwrite controls. No BaseUrl/base-URL command-line argument or environment override was found in the parser/help output.
- `DependencyManifest.cs:106-112` defines `DependencyManifest.BaseUrl` as a public field with default `http://cdn.unrealengine.com/dependencies`.
- The actual `Commit.gitdeps.xml` manifest supplies the BaseUrl XML attribute; the dependency loader reads manifest files from Build folders and carries the manifest object into each pack.
- `Program.cs:912` constructs the pack URL directly from that manifest object's BaseUrl, RemotePath, and Hash.
- Thus the source supports a manifest-level BaseUrl value, but no supported standalone CLI/environment override was identified. Changing a local manifest would only redirect downloads; it does not provide a valid alternate server or authorize an unofficial mirror.
- Repeated CDN test remains HTTP 403 with Amazon S3 `AccessDenied` via CloudFront.

Decision:
- Do not repeatedly retry the same CDN or download from unverified mirrors.
- The remaining blocker is obtaining an Epic-sanctioned dependency download route or archive for UE 4.19.0-release. The authenticated GitHub source checkout is working; it does not grant access to the separate dependency CDN objects.
- Once Epic provides an authorized route, test one known pack and verify its expected hash before considering the full dependency set.

No dependency payloads acquired; no engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged.


## 52. Official Epic support route identified; dependency access request prepared — 2026-12-24

Official support guidance checked:
- Epic directs Unreal Engine product issues to the Epic Developer Support Hub: https://dev.epicgames.com/support.
- Epic's support guidance says private/sensitive developer issues can be submitted through Developer Issue Reporting, but the requester must belong to an organization in the Developer Portal: https://developerissuereporting.epicgames.com/s/.
- General Epic Games Store support is not the correct channel for Unreal Engine technical support.

Request to Epic should ask for:
1. Confirmation whether the UE 4.19.0-release GitDependencies CDN endpoint is still supported and accessible.
2. The official replacement BaseUrl or authorized method to retrieve the exact dependency packs for commit `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`.
3. If the old CDN is retired/restricted, an Epic-sanctioned archive or alternative delivery route, with hashes/manifests preserved.

Diagnostic evidence:
- Authenticated GitHub clone of Epic `4.19.0-release` succeeds.
- GitDependencies source uses manifest `BaseUrl` and has no discovered CLI/environment BaseUrl override.
- CDN response is HTTP 403 / Amazon S3 `AccessDenied` through CloudFront. A representative request ID from the diagnostic is `HDENY684X6GWG6RZ`.
- Relevant diagnostic: https://github.com/h94687820/DarkLab-port/actions/runs/51541797764

No Epic ticket has been submitted by automation; this report records the official route and prepared request. No credentials or PAT values included. No dependency payloads acquired; no build/APK; no paid service; `master` unchanged.


## 53. Official Epic UE 4.19.0-release dependency manifest asset discovered — 2026-12-24

A direct authenticated GitHub REST API query from a free Ubuntu 22.04 Actions runner successfully retrieved the official Epic release metadata for tag `4.19.0-release`:
- HTTP status: 200.
- Release name: `Unreal Engine 4.19.0`.
- Official release asset count: 1.
- Asset: `Commit.gitdeps.xml`.
- Asset size: 9,694,974 bytes.
- Official download URL: https://github.com/EpicGames/UnrealEngine/releases/download/4.19.0-release/Commit.gitdeps.xml
- Verification workflow: https://github.com/h94687820/DarkLab-port/actions/runs/51542229165
- Job: `159293673116`, completed successfully.

This is a promising official alternative to waiting for support: Epic attached a release-specific dependency manifest to the exact UE 4.19.0 release. The asset has been identified but **has not yet been downloaded, parsed, compared with the source-tree manifest, or used for GitDependencies acquisition**. Do not claim the CDN issue is resolved yet.

Next validation:
1. Download this exact official asset on the free runner using the existing `UE_SOURCE_TOKEN` secret.
2. Record its SHA-256, XML BaseUrl, and File/Blob/Pack counts.
3. Compare it with the manifest in the source checkout.
4. If the release asset is a corrected manifest, replace only the temporary runner checkout's manifest (never the committed Epic source or DarkLab project) and run a controlled one-pack acquisition test.
5. Verify the acquired pack against the manifest's expected hash before considering any larger download.

No dependency payload pack acquired in this check; no engine build, project build, cook, APK, installation, or phone test. No paid service used; `master` unchanged and PR #1 remains unmerged.


## 54. Official release asset download route corrected; API retrieval test queued — 2026-12-24

Epic's official 2023 GitHub dependency-disruption announcement was independently checked. It states that official release versions from UE 4.11 through 5.1.1 need the release-attached replacement `Commit.gitdeps.xml` to restore dependency downloads. This directly includes UE 4.19.0-release. Source: https://forums.unrealengine.com/t/upcoming-disruption-of-service-impacting-unreal-engine-users-on-github/1155880

The first attempt to download the release asset from its browser URL using an HTTP Basic header returned HTTP 404. The release metadata endpoint itself had already returned HTTP 200 and listed the exact asset. This indicates the browser-download URL/authentication path is not suitable for this private repository workflow; it does not invalidate the asset metadata.

Corrective workflow change:
- Use the authenticated GitHub REST release metadata endpoint to obtain the exact asset ID by matching `Commit.gitdeps.xml`.
- Download the asset through `GET /repos/EpicGames/UnrealEngine/releases/assets/{asset_id}` with `Accept: application/octet-stream` and the existing Actions secret.
- Never print or persist the token; unset it after download.
- Parse the downloaded XML and record byte count, SHA-256, BaseUrl, and File/Blob/Pack counts.
- Workflow file: `.github/workflows/ue419-release-manifest-inspection.yml`.
- Corrective commit: `f286742a5c86e904f2d470013c901e8605a49196`.
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51542540837
- Job ID: `159294706014`, queued at report update.

Next:
1. Confirm the release asset downloads through the API.
2. Compare the downloaded manifest to the source-tree manifest.
3. If its BaseUrl and entries are valid for this release, use it only in the disposable runner checkout and test one exact dependency pack.
4. Verify the pack hash before any bulk acquisition.

No dependency pack has been acquired yet. No engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged and PR #1 remains unmerged.


## 55. Official UE 4.19 release manifest downloaded and parsed successfully — 2026-12-24

The official release asset was successfully downloaded from Epic's private GitHub release using the authenticated GitHub REST asset endpoint (not the browser download URL).

Run: https://github.com/h94687820/DarkLab-port/actions/runs/51542540837
Job: `159294706014` — success.

Verified asset:
- Release asset ID: `107589075`.
- Name: `Commit.gitdeps.xml`.
- Downloaded bytes: `9,694,974` (matches release metadata).
- SHA-256: `29365eb3875d2d07f72283d14a77e1211c9a5823837022b1d03493daf85d9a4d`.
- XML root: `DependencyManifest`.
- BaseUrl: `http://cdn.unrealengine.com/dependencies`.
- File entries: `36,763`.
- Blob entries: `25,529`.
- Pack entries: `3,375`.

Important:
- This proves the official release asset can be retrieved and parsed.
- Its BaseUrl still points to the same CDN host that returned 403.
- The file/blob/pack counts differ from the source manifest inventory previously recorded (source inventory: 36,764 File entries). Therefore it must be compared against the exact source-tree manifest before use. It may contain corrected hashes/pack records or other structural changes, but that is not yet established.
- Do not yet replace the runner manifest or start dependency acquisition based only on the successful asset download.

Next controlled step:
- Fetch the exact Epic `4.19.0-release` source manifest in a disposable runner checkout.
- Compare source-tree and release-asset manifests by SHA-256, XML attributes, element counts, and record-level differences.
- If the release asset differs in the intended dependency pack metadata, select one pack and test its exact official URL and expected hash. If it retains the inaccessible CDN endpoint and no authorized route exists, stop rather than assume the XML alone fixes the 403.

No dependency payload pack acquired; no engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged and PR #1 remains unmerged.


## 56. Source-versus-release manifest comparison workflow queued — 2026-12-24

The release-asset download succeeded in section 55. Before replacing the source-tree manifest or attempting any dependency download, a read-only comparison workflow was created.

Workflow:
- `.github/workflows/ue419-release-manifest-inspection.yml`
- Commit: `673efc0fbb560507c5d0fa81edf253cc42f9c00a`
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51542636565
- Job: `159295033675`
- Status at report update: queued.

The workflow:
1. Downloads the exact official release asset through the authenticated GitHub API.
2. Uses a shallow, blob-filtered checkout of Epic's exact `4.19.0-release` tag.
3. Reads only `Engine/Build/Commit.gitdeps.xml` from that source ref.
4. Compares the source manifest and release asset by SHA-256, XML root attributes, File/Blob/Pack counts, byte identity, and a bounded diff excerpt.

No engine source or DarkLab files are modified by this comparison. No dependency pack download is attempted. Next decision depends on the comparison result; the release manifest's unchanged CDN BaseUrl means it must not be assumed to bypass the 403 by itself.

No dependency payload acquired; no engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged and PR #1 remains unmerged.


## 57. First source-manifest comparison failed during partial clone; authentication handling corrected — 2026-12-24

Run: https://github.com/h94687820/DarkLab-port/actions/runs/51542636565
Job: `159295033675` — failed before reading or comparing either manifest.

Observed failure:
- The shallow, filtered clone warned that the annotated tag ref was not itself a commit.
- Git then attempted to fetch the promised manifest blob from the promisor remote after the one-command `git -c http.extraheader` scope had ended.
- That follow-up fetch had no credentials and failed with a noninteractive username prompt.
- The official release asset download itself succeeded earlier in the same job; the failure is isolated to the source-manifest retrieval strategy.

Corrective workflow:
- Initialize a minimal repository directly.
- Configure the authenticated Git extraheader persistently in that temporary repository's local config.
- Fetch the exact already-verified peeled source commit `8e4560b8c22b309e73ff0ce90377742c3dfe13cc` with `--depth=1 --filter=blob:none`.
- Read only `Engine/Build/Commit.gitdeps.xml` from `FETCH_HEAD`.
- Unset the local auth header immediately after extracting the manifest.

Corrected workflow commit: `1ca4facdc18056141bc4beea6a51730c6e1a3acb`.
Run: https://github.com/h94687820/DarkLab-port/actions/runs/51542712918
Job: queued at report update.

No source manifest comparison completed yet. No dependency pack downloaded, no engine/project build, cook, APK, installation, or device test. No paid service; `master` unchanged and PR #1 remains unmerged.


## 58. Official Epic release manifest differs materially from source-tree manifest — 2026-12-24

Corrected comparison workflow completed successfully:
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51542712918
- Job: `159295282708`.
- Exact source commit: `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`.
- Both files were retrieved through authenticated Epic GitHub access; no full engine checkout was performed.

SHA-256:
- Official release asset: `29365eb3875d2d07f72283d14a77e1211c9a5823837022b1d03493daf85d9a4d`.
- Source-tree manifest: `ca55827aa24a264224de9e42ef640dd2cf13eff169d69368dc4505187c35fdc5`.
- Byte-identical: false.

XML inventory:
| Element | Source tree | Official release asset |
| File | 36,764 | 36,763 |
| Blob | 25,530 | 25,529 |
| Pack | 2,479 | 3,375 |

Both root elements are `DependencyManifest` and both declare `BaseUrl="http://cdn.unrealengine.com/dependencies"`.

Interpretation:
- The official release attachment is materially different and has 896 more Pack entries.
- This is consistent with Epic's guidance to use the release-attached replacement manifest for affected versions.
- However, the release asset still names the same CDN BaseUrl that returned 403 in prior tests. Therefore, the asset difference alone does not prove the CDN is accessible or that the 403 is resolved.
- The earlier diff excerpt was truncated by a pipe (`head`) after the first 100 lines; the workflow still completed successfully. The XML-level counts and SHA-256 values above are complete.

Next controlled test:
1. Inspect the schema/attributes of the official release asset's Pack entries.
2. Select one exact pack and compute its URL from the release manifest's BaseUrl/RemotePath/Hash fields.
3. Attempt a small ranged request and, if possible, one full pack download.
4. Verify the downloaded payload against the manifest's expected hash before considering bulk acquisition.
5. Do not modify the committed source tree or DarkLab files; use the release manifest only in the disposable runner workspace.

No dependency payload pack has yet been acquired. No engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged and PR #1 remains unmerged.


## 59. Official release Pack schema inspection queued — 2026-12-24

After the successful source/release comparison, a read-only workflow was added to inspect the first five Pack records in Epic's official 4.19.0 release manifest, including their attributes and child fields. This is needed to construct one exact test URL from the manifest rather than guessing the CDN path.

- Workflow: `.github/workflows/ue419-release-manifest-inspection.yml`
- Commit: `6d7b8b14f10eef9cef75a90180e68c77ca710e67`
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51542901184
- Job: `159295896073`
- Status at report update: queued.

No pack URL or payload request has been attempted yet. Once the schema is confirmed, the next test will request a small byte range from exactly one pack, then (only if reachable) download and verify that one pack's hash. The official manifest is still used only as a temporary runner artifact; no committed source file is changed.

No dependency payload pack acquired; no engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged and PR #1 remains unmerged.


## 60. Official release Pack record schema confirmed — 2026-12-24

Workflow succeeded:
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51542901184
- Job: `159295896073`.
- Official release manifest contains 3,375 Pack records.
- Root BaseUrl remains `http://cdn.unrealengine.com/dependencies`.
- Pack entries have attributes `Hash`, `Size`, `CompressedSize`, and `RemotePath`, with no child elements.
- Example first record: Hash `00024e0f6f3c194f41fd9d5c3afa1aaa548be42b`, Size `2097146`, CompressedSize `523058`, RemotePath `UnrealEngine-ceb414f2e1e3da04`.

This confirms metadata fields and gives a small candidate payload (~511 KiB compressed), but does not yet establish the exact URL suffix/order. Next step: inspect Epic's GitDependencies implementation at the exact UE 4.19 release commit to recover the URL construction verbatim. Only after that will a single ranged request be attempted. No pack request/download yet.

No dependency payload pack acquired; no engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged and PR #1 remains unmerged.


## 61. Exact GitDependencies URL-builder inspection queued — 2026-12-24

The official Pack schema was confirmed, but the precise URL composition must be read from Epic's implementation rather than inferred. A read-only workflow now fetches the exact UE 4.19.0-release source commit and searches the GitDependencies implementation for the code that combines BaseUrl, RemotePath, and Hash.

- Workflow: `.github/workflows/ue419-release-manifest-inspection.yml`
- Commit: `dcbca9626da98107804e9caf09f0a50407fd9b59`
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51543049080
- Status at report update: queued.

No CDN request or pack download has been made in this step. Once the URL builder is confirmed, test one small official pack with a bounded range request, then verify the full payload hash if reachable.

No dependency payload pack acquired; no engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged and PR #1 remains unmerged.


## 62. Exact Epic GitDependencies pack URL confirmed; one-pack test queued — 2026-12-24

The exact UE 4.19.0-release source inspection succeeded:
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51543049080
- Job: `159296389689`.
- Source commit: `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`.
- Epic's code constructs the pack URL exactly as: `String.Format("{0}/{1}/{2}", RequiredPack.Manifest.BaseUrl, RequiredPack.Pack.RemotePath, RequiredPack.Pack.Hash)` at `Engine/Source/Programs/GitDependencies/Program.cs:912`.

A controlled workflow was added to use the official release attachment and test only the first pack (expected compressed size 523,058 bytes): first a one-byte range probe, then a full download only if the endpoint responds with HTTP 206 or 200, followed by exact byte-count and SHA-1 comparison against the manifest. It does not run the bulk dependency acquisition.
- Workflow file: `.github/workflows/ue419-release-manifest-inspection.yml`
- Commit: `c81834926987c5b7de3d97044b50c9e947bfbdc5`
- Run status: pending/awaiting Actions discovery at the time of this report update.

This is the first direct test of a pack URL derived from Epic's official release manifest. No pack request result is available yet.

No dependency payload pack acquired yet; no engine/project build, cook, APK, installation, or phone test. No paid service; `master` unchanged and PR #1 remains unmerged.


## 63. Official single-pack download succeeded, SHA-1 interpretation requires source verification — 2026-12-24

Controlled test run: https://github.com/h94687820/DarkLab-port/actions/runs/51543152459 (job `159296733407`).
- Official release manifest fetched successfully.
- Exact first-pack URL derived from Epic source: `http://cdn.unrealengine.com/dependencies/UnrealEngine-ceb414f2e1e3da04/00024e0f6f3c194f41fd9d5c3afa1aaa548be42b`.
- Range probe: HTTP 206, exactly 1 byte.
- Full pack download: HTTP 200, exactly 523,058 bytes, matching `CompressedSize`.
- Manifest pack `Hash`: `00024e0f6f3c194f41fd9d5c3afa1aaa548be42b`.
- SHA-1 of downloaded bytes: `bd2c15d0bedf6f62581fcf92ea4a52de9d81cc5d`, not equal to manifest `Hash`.
- The test therefore correctly failed its integrity check; do not treat the pack as verified or begin bulk acquisition.

Follow-up workflow added to inspect the exact Epic GitDependencies hash-validation implementation before changing any verification assumption:
- Workflow run: https://github.com/h94687820/DarkLab-port/actions/runs/51543299777
- Status at report update: queued.

Important progress: the CDN is reachable for the exact official release pack URL, and one complete pack can be downloaded. Remaining issue is understanding the official pack-hash semantics or whether the selected manifest's hash identifies a different representation. No dependency batch downloaded; no engine build, cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 64. Epic pack hash semantics identified; decompressed-stream verification queued — 2026-12-24

Official source inspection succeeded: https://github.com/h94687820/DarkLab-port/actions/runs/51543299777 (job `159297224445`). It establishes the reason the first raw-file SHA-1 comparison was wrong:
- `Program.cs:1171-1180`: GitDependencies creates a SHA1 hasher and passes a `GZipStream` (decompressed content) into `ExtractFilesFromRawStream`.
- `Program.cs:1184-1188`: it compares the resulting SHA-1 against the manifest pack hash.
- Therefore the manifest `Pack.Hash` is the SHA-1 of the decompressed pack stream, not the compressed `.gz` bytes. The compressed file's SHA-1 mismatch was expected and does not establish corruption.

A new controlled test was queued to download the same single official pack, confirm compressed byte count, decompress it as gzip, and compare SHA-1 of the complete decompressed stream against the manifest hash:
- Workflow: `.github/workflows/ue419-release-manifest-inspection.yml`
- Commit: `19b0ecd026fcf8dd1557c99339ec5db288f5a4b6`
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51543415021
- Status at this update: queued.

No bulk download started. No engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 65. First official Epic pack fully verified — 2026-12-24

Run: https://github.com/h94687820/DarkLab-port/actions/runs/51543415021 (job `159297611834`) completed successfully.
- Official release asset `Commit.gitdeps.xml` downloaded through GitHub's authenticated release-assets API.
- Exact pack URL derived from Epic's own `Program.cs`.
- Downloaded compressed size: 523,058 bytes; manifest expected: 523,058 bytes.
- Gzip decompressed stream size: 2,097,146 bytes.
- SHA-1 of decompressed stream: `00024e0f6f3c194f41fd9d5c3afa1aaa548be42b`, exactly matching the official manifest and Epic's verification implementation.
- Result: `OFFICIAL_PACK_DECOMPRESSED_HASH_VERIFIED`.

This proves the official release attachment, CDN URL construction, pack download, gzip decoding, and integrity verification work for one real pack. It does not yet prove all packs are accessible or that the entire engine dependency set fits in the runner. Next step is a read-only inventory of the official release manifest's Linux + Android required pack set and exact total compressed size before bulk download.

No bulk dependency acquisition started; no engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 66. Official manifest Linux + Android dry-run inventory queued — 2026-12-24

Following successful verification of the first real pack (section 65), a read-only inventory workflow was added. It checks out UE 4.19.0-release source, installs the verified NDK r12b to enable Android dependency selection, replaces the source-tree manifest with Epic's official release-attached `Commit.gitdeps.xml`, builds GitDependencies, and runs `--dry-run` only. The workflow contains no pack download step.
- Workflow run: https://github.com/h94687820/DarkLab-port/actions/runs/51543664482
- Commit: `b0f363b1a26682e6796b26e4036d78766274b40d`
- Status at this report update: queued.
- Purpose: confirm the official manifest's Linux + Android dependency selection and inspect the actual required-file/pack summary before committing runner disk to a bulk acquisition.

The first official pack is fully verified using Epic's decompressed-stream SHA-1 procedure. No bulk dependency download started; no engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 67. Dry-run inventory attempt failed due to premature token unset; corrected rerun queued — 2026-12-24

The first official-manifest inventory run failed before GitDependencies was invoked:
- Failed run: https://github.com/h94687820/DarkLab-port/actions/runs/51543664482
- Job log pinpointed `UE_SOURCE_TOKEN: unbound variable` immediately after NDK r12b checksum verification and before fetching Epic's release manifest attachment.
- Root cause: the workflow unset `UE_SOURCE_TOKEN` after creating the Git HTTP auth header, then later attempted to use that same token for the authenticated GitHub release asset API. No dependency pack was downloaded and the dry-run did not execute.

Correction: retain the secret only for the required authenticated source/manifest operations, then unset it immediately after the official release manifest asset has been downloaded. The fix was committed to `ci/free-runner-preflight` as `77f5b5db96b1ec17f46993e56e8f83a44bd9242a`.
- Corrected inventory run: https://github.com/h94687820/DarkLab-port/actions/runs/51543953365
- Status when recorded: queued.
- No secret value was printed or added to the report.

The previous successful one-pack integrity verification remains valid (section 65). This failed inventory run does not change that result. No bulk acquisition, engine build, project build/cook, APK, installation, or phone test has occurred. `master` unchanged; PR #1 unmerged; no paid service used.


## 68. Official Epic release-manifest Linux + Android dry-run passed — 2026-12-24

Corrected run: https://github.com/h94687820/DarkLab-port/actions/runs/51543953365 (job `159299383336`) completed successfully.
- Epic source checkout at exact UE 4.19.0-release commit succeeded.
- Official NDK r12b downloaded and SHA-1 verified.
- Official release-attached `Commit.gitdeps.xml` downloaded through GitHub's authenticated release-assets API.
- GitDependencies built successfully with Mono/xbuild.
- `NDKROOT` was set before dependency selection, activating the Android dependency selection path.
- GitDependencies reported: `Checking dependencies (excluding Win32, Win64, Mac)...` and exited 0.
- The dry-run log contains 29,915 unique `Add` paths (no duplicate paths), plus the initial check line. Artifact: `ue419-official-manifest-linux-android-dryrun`, ID `17749589353`, 181,058 bytes compressed; the expanded text log is 2,501,127 bytes.
- Runner capacity after checkout, NDK, manifest and Mono setup: 146 GiB filesystem, 65 GiB used, 81 GiB available.
- No dependency payload pack was downloaded; this was strictly a dry-run.

Important: 29,915 is the selected file-path count, not the pack count or total download size. The dry-run output does not itself report exact selected compressed pack bytes. Before bulk acquisition, the next step is to calculate the exact set of manifest packs and sum their `CompressedSize` values for the selected paths, then compare the total and extraction footprint against runner capacity. The previously measured 5.461 GiB figure was for an earlier source-manifest selection and must not be reused as the official-release-manifest total.

No bulk dependency acquisition, engine build, project build/cook, APK, installation, or phone test has occurred. `master` unchanged; PR #1 unmerged; no paid service used.



## 69. Exact official manifest record-mapping inspection queued — 2026-12-24

The successful dry-run in section 68 produced the selected file paths but did not report selected Pack hashes or compressed-byte totals. To avoid estimating from the earlier source-tree manifest or summing every pack in the release manifest, the next check inspects the official release XML's File, Blob, and Pack record relationships alongside the exact dry-run output.

- Workflow: `.github/workflows/ue419-release-manifest-inspection.yml`
- Commit: `87aa6d435a0e5d718715c5b755a216d93b9ad479`
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51544334236
- Purpose: print representative XML record attributes/child relationships after repeating the official Linux + Android dry-run. This is a diagnostic step only; it does not download dependency packs.

Once the mapping is confirmed, the follow-up will compute the distinct selected pack set and sum each pack's `CompressedSize`, with separate Linux/Android breakdowns if the manifest metadata supports that distinction. Compare both compressed download bytes and expected expanded payload bytes to actual runner capacity before authorizing any bulk acquisition.

No bulk dependency pack downloaded; no engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 70. Exact pack accounting workflow repaired and rerun queued — 2026-12-24

The XML schema is now confirmed from the official Epic release attachment:
- `Files/File`: `Name` and content `Hash`.
- `Blobs/Blob`: `Hash`, uncompressed `Size`, owning `PackHash`, and `PackOffset`.
- `Packs/Pack`: `Hash`, expanded `Size`, compressed `CompressedSize`, and `RemotePath`.

This supplies the mapping needed for exact accounting: selected dry-run paths → File hash → Blob → PackHash → Pack.CompressedSize. The first attempt to insert this calculation into the workflow malformed the YAML/heredoc and failed before a runner job started; no dependency download occurred. The workflow was then rebuilt cleanly as a complete file, with the calculation performed only after a successful dry-run.

- Corrected workflow commit: `12f8ffe4323333d7e94b4f4d8a3f25bc744b43c1`
- Rerun: https://github.com/h94687820/DarkLab-port/actions/runs/51544716795
- Status at report update: queued.
- Expected outputs: unique selected paths/blobs/packs, missing mapping counts, exact compressed bytes and expanded bytes. Any missing mapping causes the audit to fail rather than produce a misleading total.

No bulk dependency packs downloaded; no engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 71. Pack-accounting parser correction — 2026-12-24

The first accounting workflow run completed at the Actions level, but its output exposed a parser defect: the Python regex was double-escaped and matched zero `Add` paths. It consequently printed a zero-byte total, which is **not a valid dependency size** and must not be used. The successful workflow status only confirmed that the script ran; it did not validate the accounting result.

Correction:
- Changed the expression to match actual `Add <path>` lines.
- Added a hard failure if zero paths are parsed, preventing another false zero-byte pass.
- No dependency packs were downloaded.

Corrected workflow commit: `eacb086c0c510e58462ba4cc60391023a0392aa2`. A fresh run is triggered by this commit; its result must show non-zero selected paths, pack counts, and byte totals before proceeding.

No bulk dependency packs downloaded; no engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 72. Follow-up run blocked by workflow validation — 2026-12-24

The zero-path guard correctly prevented the first parser defect from being accepted as a valid size. Subsequent correction attempts did not reach a runner job (GitHub Actions reports failure with no jobs), so they have not produced a trustworthy total. The workflow file is being treated as invalid before job execution; no new dependency downloads occurred.

Current state:
- Official XML mapping is understood.
- The previous apparent zero-byte result is invalid and discarded.
- Exact selected pack size is still unknown.
- No bulk dependency pack downloaded.

Do not proceed to bulk acquisition until a valid workflow run reports non-zero selected paths and packs, zero missing File/Blob/Pack mappings, and exact compressed/expanded byte totals. No engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 73. Root cause of workflow validation failures found and corrected — 2026-12-24

Inspection of the actual workflow file showed why the recent Actions runs failed before creating a job: an earlier string-replacement edit had left a duplicated fragment of the Python accounting block appended after the valid YAML workflow (after the artifact-upload step). This made the workflow file invalid. The Python regex line itself was valid in the current file; the trailing duplicate YAML/source fragment was the validation blocker.

Correction:
- Removed the entire duplicated trailing fragment.
- Preserved the single intended dry-run accounting script and artifact step.
- The corrected workflow is now committed as `c14e52003d95a801e3c7f9e7af5a3f3e6a467505`.
- A new push-triggered run should validate and execute the inventory. Its output must still be checked for non-zero paths/packs and complete mappings.

No dependency packs downloaded; no engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 74. Exact official Linux + Android dependency pack accounting passed — 2026-12-24

Workflow run: [51546241889](https://github.com/h94687820/DarkLab-port/actions/runs/51546241889)  
Job: `159306995708` — success. The corrected workflow validated and executed end-to-end.

The dry-run used the official Epic Games release-attached `Commit.gitdeps.xml` for `4.19.0-release`, with NDK r12b present so Android dependencies were included. No dependency packs were downloaded during this inventory.

Verified accounting:
- GitDependencies dry-run exit: 0.
- `Add` paths: 29,915; unique selected paths: 29,915.
- Missing File records: 0.
- Unique selected Blobs: 19,872; missing Blob records: 0.
- Unique selected Packs: 2,781; missing Pack records: 0.
- Total compressed pack bytes: 6,558,843,320 bytes = 6.108 GiB.
- Total expanded pack bytes: 19,306,537,704 bytes = 17.981 GiB.
- Result marker: `OFFICIAL_SELECTED_PACK_ACCOUNTING_PASS`.
- Runner disk after inventory: 146 GiB total, 65 GiB used, 81 GiB available.

The prior zero-byte result is superseded and remains invalid; this run is the first complete accounting with non-zero counts and zero missing manifest mappings. The estimate is for the selected Linux + Android dependency pack set, not the final APK size or total engine/build workspace.

Next step: perform a controlled real acquisition using the official manifest and verify each pack by the decompressed-stream SHA-1 expected by UE4.19. Although the exact CDN had returned 403 in earlier tests, one representative official pack was previously downloaded successfully and its decompressed hash verified; full acquisition is not yet proven.

No full dependency payload was downloaded in this run; no engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 75. Controlled ten-pack official acquisition test launched — 2026-12-24

Following the successful exact size accounting, a new workflow was added to validate real CDN acquisition before any bulk download.

Workflow: `.github/workflows/ue419-pack-acquisition-test.yml`  
Commit: `156b04ca54ada48f7d951cc5cbd86fbb872fa619`  
Run: https://github.com/h94687820/DarkLab-port/actions/runs/51547070697  
Status at report update: queued.

The test repeats the official Epic source checkout, official release manifest retrieval, NDK r12b setup, and Linux + Android dry-run selection. It then selects ten unique packs from the actual selected set and downloads them from the manifest's official BaseUrl. For every pack it checks:
- Downloaded compressed byte count equals manifest `CompressedSize`.
- Gzip decompression succeeds.
- Expanded byte count equals manifest `Size`.
- SHA-1 of the decompressed payload equals the manifest Pack hash.

The test removes each temporary pack after verification, so it is a validation probe rather than a partial bulk cache. Any HTTP failure, size mismatch, decompression failure, or hash mismatch stops the workflow. No full dependency acquisition is authorized by this test.

No pack download result is claimed yet; the run is queued. No engine build, project build/cook, APK, installation, or phone test. `master` unchanged; PR #1 unmerged; no paid service used.


## 76. Acquisition-test workflow expression escaping corrected — 2026-12-24

A source review immediately after creating the controlled acquisition workflow found that JavaScript raw-string construction had preserved escape backslashes before GitHub expression markers and the Bash `PIPESTATUS` expansion. Those backslashes would have prevented the intended environment/artifact expressions and pipeline status expansion from working correctly.

Correction:
- Removed the unintended backslashes from all `${...` expressions in the workflow source.
- Confirmed the workflow now contains the normal GitHub Actions expressions and Bash `${PIPESTATUS[0]}`.
- Corrected workflow commit: `f863f01fb9a0bef692b92e0cb9db5d406f73473d`.

The earlier run triggered from the pre-correction commit is not considered a valid acquisition test. The corrected push triggers a fresh run; only that run's logs will determine whether the ten-pack test passes. No bulk dependency download has been performed.


## 77. Corrected controlled acquisition run active — 2026-12-24

The first test run from commit `156b04ca54ada48f7d951cc5cbd86fbb872fa619` (run `51547070697`) failed before the pack test because the escaped GitHub secret expression left `UE_SOURCE_TOKEN` unavailable; Git then could not authenticate to the Epic source repository. No dependency pack was downloaded in that failed attempt.

After correcting expression escaping in commit `f863f01fb9a0bef692b92e0cb9db5d406f73473d`, a fresh run started:
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51547125387
- Job: `159309910915`
- Status at report update: in progress.

This is the only run to evaluate for the ten-pack acquisition test. Its final result must show ten `PACK_VERIFIED` records and the terminal marker `RESULT=TEN_OFFICIAL_PACKS_DOWNLOADED_AND_VERIFIED` before the controlled test is considered successful. No bulk acquisition is authorized yet.


## 78. Controlled ten-pack official acquisition passed — 2026-12-24

Workflow run: [51547125387](https://github.com/h94687820/DarkLab-port/actions/runs/51547125387)  
Job: `159309910915` — success.

The corrected workflow selected ten unique packs from the official Epic `4.19.0-release` Linux + Android dependency set and downloaded all ten from the manifest's official CDN BaseUrl. The logs contain ten `PACK_VERIFIED` records and the terminal marker `RESULT=TEN_OFFICIAL_PACKS_DOWNLOADED_AND_VERIFIED`.

For every pack, all checks passed:
- Downloaded compressed byte count matched manifest `CompressedSize`.
- Gzip decompression succeeded.
- Expanded byte count matched manifest `Size`.
- SHA-1 of the decompressed payload matched the manifest Pack hash.

Test batch totals: 5,062,645 compressed bytes and 17,606,977 expanded bytes. The runner ended with 81 GiB available disk. This proves that the official CDN is currently serving the tested objects and that the acquisition/hash-verification path works. It does not yet prove all 2,781 packs are downloadable.

Next step: begin full acquisition of the 2,781 selected Linux + Android packs (6.108 GiB compressed; 17.981 GiB expanded) using the official release manifest and GitDependencies' own verification. The ten-pack test files were intentionally removed after verification; only its selection/log artifact was retained.

No full dependency set downloaded yet; no engine build, project build/cook, APK, installation, or phone test. master unchanged; PR #1 unmerged; Path B not started; no paid service used.


## 79. Full official dependency acquisition workflow prepared — 2026-12-24

After the ten-pack test passed, a dedicated full-acquisition workflow was added:
- File: `.github/workflows/ue419-full-dependency-acquisition.yml`.
- Initial workflow commit: `2e3320b2f545abaf86ff1b561fffbc2e7fbbcf79`.
- Immediate source correction: `9b86d1c2d5489d0590fe338cb3b27359ce396483`.

The workflow is designed to:
1. Check out Epic's official UE 4.19.0-release source.
2. Install and SHA-1 verify the official Android NDK r12b.
3. Download the official release-attached Commit.gitdeps.xml using the authorized GitHub release asset API.
4. Build GitDependencies under Mono.
5. Acquire the complete selected Linux + Android dependency set from the official manifest.
6. Run GitDependencies dry-run again and require zero remaining Add paths.
7. Preserve acquisition and post-check logs as a short-lived Actions artifact.

Source review caught and corrected an ordering defect before treating the workflow as valid: the source token must remain available until the official release manifest asset is downloaded, then it is unset. The correction is in commit `9b86d1c2d5489d0590fe338cb3b27359ce396483`.

Expected workload from the verified inventory is 2,781 packs, 6,558,843,320 compressed bytes (6.108 GiB), and 19,306,537,704 expanded bytes (17.981 GiB). The workflow requires at least 35 GB free before starting. It does not yet claim that the full set has downloaded. The runner's filesystem is temporary; this workflow is an acquisition/verification stage, not a persistent dependency archive or an APK build.

Current status: waiting for the corrected workflow run and its logs. No full dependency acquisition result is claimed; no engine build, project build/cook, APK, installation, or phone test. master unchanged; PR #1 unmerged; Path B not started; no paid service used.


## 80. Full official Linux + Android dependency acquisition passed — 2026-12-24

Workflow run: [51547824349](https://github.com/h94687820/DarkLab-port/actions/runs/51547824349)  
Job: `159312218256` — success. This is the corrected run from workflow commit `9b86d1c2d5489d0590fe338cb3b27359ce396483`. The earlier run `51547809941` from the pre-correction workflow commit failed and is not used as evidence.

Verified full acquisition:
- GitDependencies completed the selected dependency update to 100%: 29,915 / 29,915 selected paths.
- Downloaded progress reached 6,255.1 / 6,255.1 MiB.
- The post-acquisition GitDependencies dry-run exited successfully.
- `REMAINING_MISSING_PATHS=0`.
- Terminal marker: `RESULT=ALL_SELECTED_LINUX_ANDROID_DEPENDENCIES_ACQUIRED_AND_VERIFIED`.
- Final runner disk: 146 GiB total, 87 GiB used, 59 GiB available.
- Acquisition and post-check logs were uploaded as artifact ID `17752394413` (37,125 bytes); the dependency payloads themselves were not uploaded as an artifact.

This is a successful acquisition and GitDependencies integrity-validation result for the selected Linux + Android dependency set. It is not an engine compile, project compile/cook, APK, install, or phone test.

Important persistence constraint: GitHub-hosted runner storage is temporary and was destroyed after this job. The next build workflow must perform acquisition and the subsequent UE4.19 engine/project build steps in the same job (or explicitly transfer a durable verified cache); do not assume these dependencies remain available in the next run. Before launching the long build, inspect/prepare the UE4.19 Linux host toolchain because the earlier host inspection found Ubuntu 22.04 lacks the expected clang-5.0/lld-5.0 packages.

`master` unchanged; PR #1 unmerged; Path B not started; no paid service used.


## 81. UE4.19 Linux native toolchain inspection extended — 2026-12-24

Epic's official UE 4.27 Linux cross-compilation documentation lists UE 4.19/4.20 as using toolchain v11 based on Clang 5.0.0, and identifies the corresponding legacy installer package. The official UE4.19 release notes independently list Linux `v11_clang-5.0.0-centos7`. These references establish the expected toolchain version, but the Windows cross-compilation package must not be mistaken for the native Linux host compiler environment. Sources: https://dev.epicgames.com/documentation/unreal-engine/crosscompiling-for-linux?application_version=4.27 and https://www.unrealengine.com/blog/unreal-engine-4-19-released?lang=en-US.

To resolve the native-host question, `.github/workflows/ue419-linux-host-inspection.yml` was extended in commit `8a161fe64b5c188277cb470f0b222f6272304d02` to print UE4.19's Linux Setup.sh/toolchain scripts, extract official toolchain URLs from source, probe those endpoints, and inspect Ubuntu 22.04 package availability. Run: [51549602163](https://github.com/h94687820/DarkLab-port/actions/runs/51549602163), job `159318108875`.

At report update time this inspection was still running. No native Linux toolchain archive has yet been downloaded or installed, and no engine build has started. Next action is to review its output and identify the exact supported native compiler acquisition method before constructing the combined build job.


## 82. Native Linux compiler requirement clarified; official LLVM 5.0 probe started — 2026-12-24

The completed Linux host inspection (run [51549602163](https://github.com/h94687820/DarkLab-port/actions/runs/51549602163), job `159318108875`) resolved an important distinction:
- On a native Linux build host, UE4.19 `LinuxToolChain.cs` calls `LinuxCommon.WhichClang()` and uses the host's `clang`/`clang++`; it does not require the Windows cross-compilation `LINUX_MULTIARCH_ROOT` SDK.
- `UEBuildLinux.cs` returns the manual SDK status as valid on a Linux build host.
- The same `LinuxToolChain.cs` explicitly rejects Clang versions newer than 5.0 and versions older than 3.5 (and rejects 3.4); its accepted range is Clang 3.5 through 5.0.
- UE4.19 `Setup.sh` selects both `clang-5.0` and `lld-5.0` for newer Ubuntu releases. On this Ubuntu 22.04 runner, apt has no candidate for either version-specific package; default `clang`/`lld` are 14.0 and would be rejected by UBT. This is a real blocker for using the preinstalled compiler.

A new probe workflow was added to test the official LLVM 5.0.0 prebuilt Linux compiler archive from `releases.llvm.org`, verify its detached GPG signature, check Clang/LLD versions, and compile/link a minimal C++ program on Ubuntu 22.04. Workflow file: `.github/workflows/ue419-clang50-host-probe.yml`. Corrected workflow commit: `76ffa591e33124a883a791296103c9cfe4858541`. Run: [51549779324](https://github.com/h94687820/DarkLab-port/actions/runs/51549779324), queued at report update time. An earlier attempt `51549767602` used an incorrect archive-directory search depth and is not accepted as evidence.

The extended host-inspection URL extraction also had a parsing issue: ripgrep prefixed matches with file names, so its header probe mistakenly tried to interpret `Engine/...` as a URL. No CDN endpoint conclusion is drawn from that part of run 51549602163. The dedicated LLVM probe uses a fixed, official release URL and GPG signature verification instead.

No engine build has started. Do not use Clang 14 for UE4.19. The next gate is successful GPG verification and native C++ compile/link with the official Clang 5.0.0 binaries; only then prepare the combined dependency+engine+project build workflow.


## 83. Clang 5.0.0 official binary probe is running — 2026-12-24

The corrected probe run [51549779324](https://github.com/h94687820/DarkLab-port/actions/runs/51549779324), job `159318701594`, has started. Its active step is downloading the official LLVM 5.0.0 Ubuntu 16.04 x86_64 archive, fetching the detached signature and public key, verifying the signature, extracting the compiler, checking Clang/LLD, and compiling/linking a minimal C++ executable on Ubuntu 22.04. No success is claimed until the final marker `OFFICIAL_LLVM_CLANG50_VERIFIED_ON_UBUNTU2204` appears and the job concludes successfully.

The first run `51549767602` is an earlier attempt with an incorrect `find` depth and is not used as evidence. The corrected run is the sole accepted probe. Full engine build remains blocked pending this result.


## 84. Clang 5.0 probe failure diagnosed and signature validation corrected — 2026-12-24

The first official LLVM 5.0.0 probe run [51549779324](https://github.com/h94687820/DarkLab-port/actions/runs/51549779324) failed during `gpg --verify`, before extraction or compiler testing. The archive download succeeded (258,836,764 bytes; SHA-256 `171968549a12d8cf1e308004a1c31450f663359731e1524b952665f80149284b`). GPG reported `Good signature` from Hans Wennborg, fingerprint `B6C8F98282B944E3B0D5C2530FC3042E345AD05D`, but returned a non-zero status because the signing key has since expired. This is not evidence that the archive is corrupt or that Clang is incompatible; no compiler compatibility test was reached.

The probe workflow was corrected in commit `e6ced0246159e06afd42a7dec9728a7fda967143`: it now inspects machine-readable GPG status, requires a `VALIDSIG` record matching the pinned full fingerprint, and rejects `BADSIG`, `ERRSIG`, `NO_PUBKEY`, or `REVKEYSIG`. The key-expiration warning alone is accepted because the detached signature is from 2017 and verifies against the expected key. This does not skip cryptographic signature verification. New run(s) triggered by the correction: [51549974536](https://github.com/h94687820/DarkLab-port/actions/runs/51549974536) and [51549974526](https://github.com/h94687820/DarkLab-port/actions/runs/51549974526); inspect the final job result before treating the compiler as usable.

Next gate remains extraction, Clang/LLD version checks, and a native C++ compile/link test. No UE engine build or APK build has started.


## 85. Second Clang probe failure isolated to archive extraction stage — 2026-12-24

The corrected signature-check run [51549974526](https://github.com/h94687820/DarkLab-port/actions/runs/51549974526) again failed, but this time the GPG stage passed. Its machine-readable output contains `VALIDSIG` with the pinned full fingerprint `B6C8F98282B944E3B0D5C2530FC3042E345AD05D`; GPG exit code was 0. The official archive download and SHA-256 were also reproduced exactly: 258,836,764 bytes; SHA-256 `171968549a12d8cf1e308004a1c31450f663359731e1524b952665f80149284b`.

The failure occurs after SHA-256 output, at the archive extraction command (`tar -xf llvm50.tar.xz`). No Clang version or C++ compile test ran. The previous run did not capture tar's stderr, so its exact extraction error is not yet known. The workflow was amended in commit `2ad3f9b78f86f6b4acf4326c77168f00723896e7` to test the xz stream, list archive entries, capture and print extraction diagnostics, record the exit code and disk state, and upload the extraction log. Diagnostic run: [51550143938](https://github.com/h94687820/DarkLab-port/actions/runs/51550143938), queued at report update time.

This is a packaging/extraction-stage failure, not evidence of compiler incompatibility. The cryptographic signature check is now passing. No engine build has started.


## 86. Clang probe diagnostic false failure fixed — 2026-12-24

The diagnostic run [51550143938](https://github.com/h94687820/DarkLab-port/actions/runs/51550143938), job `159319919397`, failed at the archive-listing command, not during archive extraction. Its log shows:
- GPG detached-signature validation passed with the pinned LLVM release-key fingerprint.
- Archive size and SHA-256 matched the expected official archive.
- `xz -t llvm50.tar.xz` passed.
- `tar -tJf llvm50.tar.xz | head -80` emitted `tar: stdout: write error` because `head` closed the pipe after reading 80 lines while Bash `pipefail` was enabled. The script therefore stopped before running the actual extraction command. The previous report's characterization as an extraction failure was incorrect and is superseded by this diagnosis.

The workflow was corrected to write the complete archive listing to a file before displaying its first 80 lines, and to use `find -print -quit` instead of another early-closing `head` pipeline when locating Clang. The full listing is now preserved as an artifact. This correction changes only the diagnostic workflow; it does not alter the game source or compiler binaries.

Next gate: confirm the new run passes real extraction, Clang/LLD execution, and native C++ compile/link on Ubuntu 22.04. No UE engine build or APK is claimed yet.


## 87. تشخيص فشل فحص Clang بعد نجاح فك الأرشيف وإصلاح البحث عن الملف
- تشغيل GitHub Actions رقم `51550550937` (Job `159321305628`) فشل بعد أن نجحت جميع المراحل السابقة: تنزيل أرشيف LLVM 5.0.0، التحقق من بصمة SHA-256، التحقق من توقيع GPG مع بصمة المفتاح المحددة، اختبار xz، فهرسة الأرشيف، وفك الضغط (`TAR_EXIT_CODE=0`).
- السبب المحدد: أمر `find` كان يستخدم `-type f` فقط للبحث عن `*/bin/clang`. ملف `clang` في حزمة LLVM الرسمية رابط رمزي (symlink)، لذلك استبعده `find` رغم وجوده بعد فك الضغط. هذا خطأ في شرط البحث، وليس فشلاً في الأرشيف أو الاستخراج.
- الإصلاح في الالتزام `4ec86628549f2f61a5fe63a5c19de85259842fe5`: أصبح البحث يقبل الملفات العادية والروابط الرمزية (`-type f -o -type l`) ثم يتحقق من وجود المسار ومن قابليته للتنفيذ (`test -x`).
- الحالة: الإصلاح محفوظ في فرع `ci/free-runner-preflight`، ولم يُختبر بعد بتشغيل جديد. لا يوجد حتى الآن إثبات أن Clang 5.0 يعمل أو أن بناء UE4.19/ APK نجح.


## 88. تشخيص فشل تشغيل Clang 5.0 بسبب مكتبة تشغيل قديمة وإصلاحها
- تشغيل الفحص رقم `51550778811` (Job `159322083240`) وصل بنجاح إلى استخراج الأرشيف (`TAR_EXIT_CODE=0`) والعثور على `clang` في المسار الصحيح بعد إصلاح البحث عن الروابط الرمزية.
- سبب الفشل الجديد مثبت في السجل: `clang: error while loading shared libraries: libtinfo.so.5: cannot open shared object file`. أي أن ملف Clang موجود وقابل للتنفيذ، لكن بيئة Ubuntu 22.04 لا تحتوي مكتبة ncurses/tinfo القديمة التي يعتمد عليها إصدار LLVM 5.0 الموزع لأوبونتو 16.04.
- تم تعديل workflow في الالتزام `141f91b12487634fbfe15413efa42082edc78e36` لإضافة تثبيت `libtinfo5` و`libncurses5` عبر apt قبل تشغيل Clang. لم يُختبر هذا الإصلاح بعد، ويجب أن يثبت التشغيل التالي تحميل Clang ثم نجاح فحص clang/clang++ وعمليات compile/run.
- لا يوجد حتى الآن إثبات نجاح Clang 5.0 على المضيف، ولا بناء UE4.19 أو APK.



## 89. فحص Clang 5.0.0 الرسمي نجح على Ubuntu 22.04 — 2026-12-24

Workflow: `.github/workflows/ue419-clang50-host-probe.yml`  
Run: [51551016051](https://github.com/h94687820/DarkLab-port/actions/runs/51551016051)  
Job: `159322824007` — **success**  
Commit الذي شغّل الفحص: `141f91b12487634fbfe15413efa42082edc78e36`

تم التحقق من السجل النهائي وظهرت العلامة:
`RESULT=OFFICIAL_LLVM_CLANG50_VERIFIED_ON_UBUNTU2204`

النتائج:
- تنزيل أرشيف LLVM الرسمي بحجم 258,836,764 بايت.
- تحقق SHA-256 مطابق: `171968549a12d8cf1e308004a1c31450f663359731e1524b952665f80149284b`.
- تحقق توقيع GPG مع بصمة المفتاح المحددة `B6C8F98282B944E3B0D5C2530FC3042E345AD05D`؛ تحذير انتهاء صلاحية المفتاح مقبول فقط بعد ظهور `VALIDSIG` المطابق.
- تثبيت `libtinfo5` و`libncurses5` عالج اعتماد التشغيل المفقود؛ أظهر `ldd` أن `libtinfo.so.5` أصبح محلولاً.
- تشغيل `clang` و`clang++` بإصدار 5.0.0 بنجاح.
- تشغيل LLD 5.0.0 بنجاح.
- اختبار ترجمة وربط وتشغيل برنامج C++ بسيط اكتمل بنجاح على Ubuntu 22.04.

هذا يحل عائق إصدار المترجم الأصلي الذي كان يمنع استخدام Clang 14. أصبح لدينا مسار مثبت لتوفير Clang/LLD 5.0.0 على المضيف. لكنه **لا يثبت بعد** أن إعداد UE4.19 كاملاً أو بناء المحرك سيعمل؛ لم يبدأ بناء المحرك أو المشروع أو APK بعد.

Artifact تشخيصي: [17753663359](https://github.com/h94687820/DarkLab-port/actions/runs/51551016051/artifacts/17753663359) (ملفات تحقق/سجلات فقط، وليس حزمة LLVM الكاملة).

### الخطوة التالية

الانتقال إلى فحص عملي محدود لـ UE4.19 على Linux: تجهيز workflow واحد يجمع استعادة مصدر المحرك واعتماديات Linux + Android التي ثبت تنزيلها، وتثبيت LLVM 5.0.0 مع مكتبات التشغيل، ثم تشغيل إعداد/بناء UBT أو هدف المحرك الأدنى المناسب. يجب أن تكون الاستعادة والبناء ضمن الوظيفة نفسها لأن ملفات runner مؤقتة. قبل أي بناء طويل، سنراجع أوامر `Setup.sh` و`Build.sh` وتسلسل UBT لتحديد نقطة اختبار صغيرة وآمنة، ونحافظ على حد مساحة القرص ووقت التشغيل. لا ننتقل إلى تغليف Android قبل إثبات أن المضيف يستطيع بناء أدوات UE4.19.

`master` لم يتغير؛ PR #1 ما زال Draft وغير مدمج؛ Path B لم يبدأ؛ لم تُستخدم خدمة مدفوعة؛ لا يوجد APK حتى الآن.



## 90. بدء اختبار UBT الفعلي على Linux — 2026-12-24

أُضيف Workflow جديد:
`.github/workflows/ue419-ubt-bootstrap-smoke.yml`

Commit إنشاء workflow: `6f75ff5df3369ba5af3bbeef53ab0e382d7534d1`  
Commit تصحيح تحقق إصدار Clang: `fe582808d79f6ac83c6d5162dabf184c065e4d85`

هدف الاختبار:
1. استعادة مصدر UE 4.19.0-release من Epic باستخدام صلاحية المستودع الخاصة، دون إظهار الرمز في السجلات.
2. تثبيت NDK r12b والتحقق من SHA-1 حتى يختار GitDependencies اعتماديات Android أيضاً.
3. بناء GitDependencies واستعادة مجموعة Linux + Android الرسمية كاملة، ثم إثبات أن dry-run لا يجد أي مسارات ناقصة.
4. تنزيل LLVM 5.0.0 والتحقق من SHA-256، واستخدام Clang/Clang++/LLD 5.0.0.
5. تشغيل `GenerateProjectFiles.sh` على مشروع DarkLab. هذه هي أول محاولة فعلية لتهيئة UnrealBuildTool (UBT) وتوليد ملفات المشروع باستخدام المحرك الحقيقي، وليست مجرد اختبار مترجم مستقل.
6. حفظ سجلات الاستعادة وUBT كـ Artifact تشخيصي.

أُصلح شرط التحقق من إصدار Clang قبل التشغيل ليقبل سطر الإصدار الفعلي دون افتراض صياغة لاحقة ثابتة.

قيود مهمة:
- جميع الاستعادة والبناء في job واحد لأن runner مؤقت.
- لا يُشغّل `UpdateDeps.sh` ولا `git clean -xfd`.
- لا يتم بناء المحرك الكامل أو APK في هذه المرحلة.
- نجاح توليد ملفات المشروع/UBT لا يعني بعد نجاح بناء UE4Editor أو Android.
- يجب فحص سجل الوظيفة وعلامة النتيجة قبل اعتبار المرحلة ناجحة.

الحالة عند تسجيل هذا القسم: Workflow أُضيف إلى فرع `ci/free-runner-preflight`، والنتيجة قيد الانتظار. لم يتغير `master`، ولم يدمج PR #1، ولم يبدأ Path B، ولم تُستخدم خدمة مدفوعة.


### 90-A. تشغيل الاختبار على GitHub Actions

بعد إضافة workflow، بدأت GitHub تشغيلين تلقائياً لأن إنشاء الملف ثم تصحيح شرط Clang نتجا عن commitين متتاليين:
- التشغيل الأول (قبل تصحيح شرط الإصدار): [51552971881](https://github.com/h94687820/DarkLab-port/actions/runs/51552971881)، commit `6f75ff5df3369ba5af3bbeef53ab0e382d7534d1`.
- التشغيل الأحدث المصحح: [51552989651](https://github.com/h94687820/DarkLab-port/actions/runs/51552989651)، commit `fe582808d79f6ac83c6d5162dabf184c065e4d85`.

وقت الفحص الأولي كان كلاهما في مرحلة استعادة المصدر والاعتماديات؛ لم يبدأ أي منهما بعد خطوة UBT. نعتمد التشغيل الأحدث المصحح لتقييم النتيجة، ولا نعتبر مجرد بدء التشغيل نجاحاً. لا تتوفر سجلات الوظيفة أثناء استمرارها؛ ستتم مراجعة النتيجة والسجل بعد انتهاء المهمة.


## 91. UBT bootstrap run failed because Clang PATH was relative; correction prepared — 2026-12-24

Corrected workflow run: [51552989651](https://github.com/h94687820/DarkLab-port/actions/runs/51552989651), job `159329313087`, commit `fe582808d79f6ac83c6d5162dabf184c065e4d85` — **failure**.

The run conclusively passed:
- Epic UE 4.19.0-release source checkout and NDK r12b setup.
- Full selected Linux + Android GitDependencies acquisition: 29,915 / 29,915 paths; 6,255.1 / 6,255.1 MiB downloaded.
- Post-acquisition check: `REMAINING_MISSING_PATHS=0`.
- Official LLVM 5.0.0 archive SHA-256 validation.
- Clang 5.0.0, clang++ 5.0.0, and LLD 5.0.0 execution in the preparation step.

**Exact failure:** The compiler archive was extracted under `$RUNNER_TEMP/ue419/llvm50`, but `CLANG_BIN` and `LLVM_ROOT` were derived as relative paths. The workflow wrote the relative `$LLVM_ROOT/bin` to `GITHUB_PATH`. In the following step, after changing directory to `$RUNNER_TEMP/ue419/Engine`, the relative PATH entry no longer pointed to the LLVM directory. The shell therefore selected Ubuntu's default `/usr/bin/clang` (version 14.0.0), and the guard correctly stopped before invoking GenerateProjectFiles/UBT.

This is a workflow path-resolution defect, not an LLVM archive, dependency-download, UE source, or UBT compilation failure. UBT itself was **not reached**.

**Correction prepared in the workflow:** Resolve `LLVM_ROOT` to an absolute canonical path using `cd ... && pwd` before writing it to `GITHUB_PATH` and `GITHUB_ENV`. Add a second-step identity check that the resolved `command -v clang` is exactly the LLVM 5.0.0 binary before running the version guard. This prevents silently using the runner's modern compiler.

Diagnostics artifact: [17753024670](https://github.com/h94687820/DarkLab-port/actions/runs/51552989651/artifacts/17753024670).

At this report update, the correction is being committed and a fresh run must pass the compiler identity check and actually execute `GenerateProjectFiles.sh` before UBT bootstrap can be evaluated. No engine build, APK, or device test is claimed. `master` remains unchanged; PR #1 remains unmerged; Path B has not started; no paid service was used.


### 91-A. Corrected UBT workflow relaunched

The absolute-path correction was committed in workflow commit `0f8a3850bb1621250d28b73858a22ec35e6d3af4`. New corrected run: [51554052716](https://github.com/h94687820/DarkLab-port/actions/runs/51554052716), run number 3. It was queued when recorded. The separate general preflight run [51554052999](https://github.com/h94687820/DarkLab-port/actions/runs/51554052999) is not the UBT test and must not be confused with it.

The UBT run must verify that `command -v clang` resolves to `$LLVM_ROOT/bin/clang` and reports version 5.0.0 before invoking `GenerateProjectFiles.sh`. Its outcome remains pending.


## 92. UBT bootstrap and DarkLab project-file generation succeeded — 2026-12-24

Corrected run: [51554052716](https://github.com/h94687820/DarkLab-port/actions/runs/51554052716)  
Job: `159332803969` — **success**  
Workflow: `.github/workflows/ue419-ubt-bootstrap-smoke.yml`  
Workflow correction commit: `0f8a3850bb1621250d28b73858a22ec35e6d3af4`

The completed job log was inspected. It confirms:
- Official Epic UE 4.19.0-release source was restored.
- NDK r12b was installed and verified for Android dependency selection.
- GitDependencies restored all selected Linux + Android dependencies: 29,915 / 29,915 paths; 6,255.1 / 6,255.1 MiB.
- Post-acquisition dry-run reported `REMAINING_MISSING_PATHS=0`.
- LLVM 5.0.0 archive SHA-256 check passed; the selected compiler path was verified as the actual absolute LLVM 5.0.0 binary.
- Clang 5.0.0 and LLD 5.0.0 executed successfully.
- `GenerateProjectFiles.sh` successfully built/launched UnrealBuildTool using Mono/xbuild.
- UBT discovered project modules and generated project metadata, including `Intermediate/ProjectFiles/DarkLab.project`, `DarkLabEditor.project`, and the engine project files, plus the root `Makefile`.
- `UBT_PROJECT_GENERATION_EXIT_CODE=0`.
- Final marker: `RESULT=UE419_UBT_BOOTSTRAP_AND_DARKLAB_PROJECT_GENERATION_PASS`.

Diagnostics artifact: [17754423270](https://github.com/h94687820/DarkLab-port/actions/runs/51554052716/artifacts/17754423270).

**What this proves:** UE 4.19 source + selected Linux/Android dependencies + legacy Clang 5.0 can successfully bootstrap UBT and generate DarkLab project files on the free Ubuntu 22.04 runner.

**What it does not prove:** A full Unreal Engine build, DarkLab C++ target compilation, Android packaging, APK generation, or real-device operation. The runner is ephemeral; acquired engine dependencies are not persisted after the job. The next build workflow must restore dependencies and continue the build in the same job (or use a deliberately persisted verified cache), while monitoring disk and time.

Next gate: inspect UE4.19 target/build scripts and construct a bounded build test that compiles the required engine/project targets before attempting Android packaging. Do not claim APK success until an APK is produced and tested on the user's phone.

`master` remains unchanged; PR #1 remains Draft and unmerged; Path B has not started; no paid service was used.


## 93. إعداد اختبار ترجمة C++ لهدف DarkLab على Linux — 2026-12-24

بعد نجاح UBT وتوليد ملفات المشروع، تمت مراجعة هدفَي المشروع:
- `Source/DarkLab.Target.cs`: نوع الهدف `Game`، ويضيف وحدة `DarkLab`.
- `Source/DarkLabEditor.Target.cs`: نوع الهدف `Editor`، ويضيف وحدة `DarkLab`.

تم إعداد Workflow جديد:
`.github/workflows/ue419-darklab-linux-build-smoke.yml`

الاختبار يستعيد مصدر UE 4.19 واعتماديات Linux + Android الرسمية داخل المهمة نفسها، ويتحقق من عدم وجود مسارات اعتماديات ناقصة، ثم يجهز Clang/LLD 5.0.0 ويشغل:
`Engine/Build/BatchFiles/Linux/Build.sh DarkLab Linux Development -project=... -NoHotReloadFromIDE`

الغرض هو اختبار ترجمة وربط كود اللعبة ووحدات المحرك اللازمة لهدف Game على Linux قبل الانتقال إلى Android. هذا ليس بناء APK ولا اختباراً على الهاتف، ولا يحل محل بناء Android النهائي. كما أن هذا الهدف Linux لا يثبت بعد أن Android toolchain صالح للتغليف.

إجراءات الحماية:
- كل استعادة الاعتماديات والبناء في job واحد بسبب مؤقتية Runner.
- فحص مساحة القرص قبل الاستعادة وقبل C++ build.
- التحقق من أن Clang المختار هو LLVM 5.0.0 الفعلي.
- حفظ سجلات GitDependencies والبناء وملفات الخرج كـ Artifact تشخيصي.
- عدم تشغيل `UpdateDeps.sh` أو `git clean -xfd`.
- عدم تعديل `master` أو دمج PR #1 أو بدء Path B.

Commit إضافة Workflow: 6bcb1b56e2a665f03faa8b37b2e6c2ac68550ecb
الحالة عند إعداد هذا القسم: تم إنشاء Workflow على فرع `ci/free-runner-preflight`، والنتيجة تنتظر تشغيل GitHub Actions ومراجعة السجل. لا يُعلن نجاح ترجمة C++ إلا بعد ظهور علامة `RESULT=DARKLAB_LINUX_DEVELOPMENT_CPP_BUILD_PASS` والتحقق من ملف الخرج.


## 94. فشل أول ترجمة C++ وإصلاح توافق sys/sysctl.h — 2026-12-24

تشغيل اختبار Linux C++ رقم [51558084025](https://github.com/h94687820/DarkLab-port/actions/runs/51558084025) أعاد:
- استعادة الاعتماديات المحددة بنجاح: 29,915/29,915، و`REMAINING_MISSING_PATHS=0`.
- Clang/LLD 5.0.0 اجتازا الفحص.
- بدأ Build.sh فعلياً بناء UnrealHeaderTool.
- توقف المترجم بسبب `fatal error: 'sys/sysctl.h' file not found` داخل `Engine/Source/Runtime/Core/Public/Linux/LinuxSystemIncludes.h:34`.
- لم يصل الفشل إلى كود وحدة DarkLab؛ حدث عند بناء UnrealHeaderTool.

التحقق من توافق UE القديم مع Linux الحديث أظهر أن إزالة هذا التضمين القديم هي المعالجة المستخدمة لهذا الخطأ في UE4 على توزيعات Linux الحديثة؛ مصدر توثيق الحالة وطريقة الإصلاح:
- Ask Ubuntu: https://askubuntu.com/questions/1243362/unreal-fails-to-build-on-linux
- Epic Developer Community: https://forums.unrealengine.com/t/recompile-ue4-physx-libraries-linux-windows-etc/1251523

تم تعديل Workflow فقط (وليس ملفات اللعبة أو فرع master) ليزيل سطر `#include <sys/sysctl.h>` من نسخة المحرك المؤقتة داخل Runner بعد checkout، مع التحقق من عدم بقاء التضمين نشطاً. لا يغيّر هذا ملفات Epic داخل مستودع DarkLab ولا يغيّر إعداد Android.

Commit الإصلاح: f2b657378bf87876175faaa3c404f1dd33c25e8f
النتيجة الجديدة ما زالت بانتظار تشغيل GitHub Actions. لا يوجد نجاح ترجمة C++ أو APK حتى الآن.

القيود والحماية: التعديل محصور في نسخة المحرك المؤقتة في job، ولا ينفذ `git clean -xfd` أو `UpdateDeps.sh`، ولا يغيّر `master`، ولا يدمج PR #1، ولا يبدأ Path B.


## 95. تصحيح ترتيب تطبيق sys/sysctl.h patch — 2026-12-24

تشغيل Linux build رقم [51559845252](https://github.com/h94687820/DarkLab-port/actions/runs/51559845252) فشل في خطوة استعادة المصدر قبل تنزيل الاعتماديات:
- سجل Git: `warning: refs/tags/4.19.0-release ... is not a commit!`
- أمر `grep` لم يجد `Engine/Source/Runtime/Core/Public/Linux/LinuxSystemIncludes.h`.
- السبب: كتلة تعديل الملف كانت تسبق `git checkout --detach 4.19.0-release`؛ أي أن ملفات شجرة العمل لم تكن قد أُنشئت بعد.
- لذلك لم يصل التشغيل إلى GitDependencies أو Clang أو Build.sh، ولا يمكن اعتباره اختباراً لنجاح إصلاح sysctl.

تم تصحيح ترتيب Workflow بحيث ينفذ checkout أولاً، ويتحقق من وجود الملف، ثم يطبق التعديل على نسخة المحرك المؤقتة. لا يتم تعديل ملفات Epic داخل مستودع اللعبة.

Workflow fix commit: 5e9edec173c3272182ad3c63ee34661188f192ab
الحالة: الإصلاح محفوظ على `ci/free-runner-preflight`، بانتظار تشغيل جديد. لا يوجد APK أو نتيجة C++ build ناجحة حتى الآن.


## 96. Linux build reaches UHT; modern glibc SIGSTKSZ incompatibility — 2026-12-24

Run [51560016011](https://github.com/h94687820/DarkLab-port/actions/runs/51560016011), job `159352634992`:
- The corrected checkout order worked; source checkout completed and the temporary `sys/sysctl.h` patch was applied.
- Official Linux + Android dependency acquisition completed: 29,915/29,915 paths, 6,255.1 MiB; postcheck `REMAINING_MISSING_PATHS=0`.
- LLVM Clang/LLD 5.0.0 verified.
- `Build.sh DarkLab Linux Development` started and UBT started compiling UnrealHeaderTool (UHT).
- New compile failure in `Runtime/Core/Public/Linux/LinuxPlatformRunnableThread.h:31`:
  `CrashHandlerStackSize = SIGSTKSZ + 192 * 1024`.
  On Ubuntu 22.04/glibc, `SIGSTKSZ` expands to `sysconf(_SC_SIGSTKSZ)`, which is not an integral constant expression; Clang 5 rejects it in this enum/constant context.
- This is an engine compatibility issue, not a DarkLab project source error. No game target executable was produced.

Temporary runner-only correction added to the workflow: replace this legacy compile-time stack-size expression with a fixed 8192-byte base plus the existing 192 KiB reserve, and assert the replacement before continuing. This preserves the existing additional reserve while avoiding glibc's runtime `sysconf` macro in a constant expression. This is not a committed change to Epic source or the game project.

Workflow patch commit: 46f6fa15996a528f66b3dd60218592a459fc694f
Status: queued/running new verification; Android packaging remains blocked until the Linux C++ smoke test succeeds.


### 96-A. Hardened exact source replacement

The SIGSTKSZ patch implementation was hardened in workflow commit `23c38f9cd7592b29db605ff403c2131bf75891dc`: it now uses a Python exact-string replacement, requires exactly one occurrence of the legacy expression, and verifies the fixed expression with fixed-string grep. This avoids ambiguity from shell regular-expression escaping. The engine source is still modified only inside the ephemeral runner.


## 97. First complete DarkLab Linux Development C++ build passed — 2026-12-24

Run [51561030557](https://github.com/h94687820/DarkLab-port/actions/runs/51561030557), job `159356052667`, completed successfully.
Verified log evidence:
- Official selected Linux + Android dependency restore: 29,915/29,915 paths; postcheck `REMAINING_MISSING_PATHS=0`.
- Clang/Clang++ 5.0.0 and LLD 5.0.0 verified.
- Temporary runner-only UE 4.19 compatibility patches applied:
  - Removed obsolete `sys/sysctl.h` include.
  - Replaced dynamic glibc `SIGSTKSZ` use in the constant expression with a fixed 8192-byte base plus the pre-existing 192 KiB reserve.
- UnrealHeaderTool compiled successfully.
- DarkLab game modules compiled, including `Module.DarkLab.gen.cpp` and `Module.DarkLab.cpp`.
- Final link succeeded: `[379/379] Link (lld) DarkLab`.
- `DARKLAB_LINUX_BUILD_EXIT_CODE=0`.
- Output verified: `Binaries/Linux/DarkLab`, 772,010,584 bytes; target metadata `DarkLab.target`, 33,647 bytes.
- Final marker: `RESULT=DARKLAB_LINUX_DEVELOPMENT_CPP_BUILD_PASS`.
- Remaining runner disk: 54 GiB.

This is the first complete C++ build of the DarkLab game target on Linux. It is not an Android build, APK, cooked content package, or device test. The runner is ephemeral; engine sources/dependencies and the 736 MiB executable are not retained beyond the run. The next stage is to build the Android target and package/cook the project in one workflow job, reacquiring the engine source and dependencies in that job. Do not infer APK readiness from this Linux success.


## 98. Android target compile workflow created — 2026-12-24

Created `.github/workflows/ue419-darklab-android-build.yml` in commit `ca92cc843e6666bf7d7b0b3c6627e89793a8736a`.

Workflow design:
- Checks out the Android-safe project branch `fix/path-a-android-safety` and restores all Git LFS assets; checks for missing files and unresolved LFS pointers.
- Restores UE 4.19.0-release source, official release dependency manifest, and the selected Linux + Android dependency set within the same ephemeral job.
- Applies the two previously verified Linux-host compatibility edits only to the temporary UE source tree.
- Installs checksum-verified NDK r12b, Android SDK API 26 / Build Tools 26.0.2, Temurin JDK 8, Gradle 3.5, and LLVM Clang 5.0 for host UBT.
- Attempts the actual `Build.sh DarkLab Android Development` target using the project's ARMv7 + ARM64 configuration.
- Uploads diagnostic logs and target outputs.

This is an Android C++ target compile test only. It does not yet cook maps/assets, run UAT BuildCookRun, produce an APK, or validate installation on a physical device. The runner is ephemeral, so all source/dependency/toolchain restoration is repeated in the same job.


## 99. Android SDK license setup stopped before target compilation — 2026-12-24

Android workflow run [51564842988](https://github.com/h94687820/DarkLab-port/actions/runs/51564842988), job `159368734475`, failed in the SDK installation step after the command-line tools archive passed its pinned SHA-256 check and extracted successfully.

Verified before the failure:
- DarkLab checkout and all 395 Git LFS assets restored; no unresolved pointers.
- UE 4.19 source checkout, NDK r12b, official Linux + Android dependencies (29,915/29,915; postcheck `REMAINING_MISSING_PATHS=0`), and Clang/LLD 5.0.0 setup passed.
- Android command-line tools archive SHA-256 passed.

Exact stop point: `yes | sdkmanager --sdk_root=... --licenses` returned a failing status. Its output had been redirected to `/dev/null`, so the underlying SDK Manager diagnostic was not retained. The subsequent API 26 / Build Tools install, JDK8 setup, Gradle setup, and Android C++ target compilation were skipped. This is not evidence of an Android compiler or DarkLab source failure.

Workflow correction committed after this run: preserve the SDK Manager license output in `sdkmanager-licenses.log`, record Java and SDK Manager versions, capture the actual SDK Manager pipeline exit code, and upload the new log as a diagnostic artifact. This is deliberately diagnostic rather than assuming the cause. The next run must reveal the SDK Manager's own error before choosing a targeted fix.

Run diagnostics artifact: [17758788257](https://github.com/h94687820/DarkLab-port/actions/runs/51564842988/artifacts/17758788257) (does not include the suppressed SDK Manager output from this first attempt).

No Android target compile, APK, or device test is claimed. `master` remains unchanged, PR #1 remains unmerged, and Path B has not started.


## 100. Android SDK Manager JDK version mismatch — diagnosis and correction — 2026-12-24

Android workflow run [51566045875](https://github.com/h94687820/DarkLab-port/actions/runs/51566045875), job `159372821631`, failed at the Android SDK installation step. The retained log now establishes the exact cause:

- The runner's active Java was Temurin OpenJDK `11.0.33.1`.
- The downloaded Android command-line tools explicitly reported: `This tool requires JDK 17 or later. Your version was detected as 11.0.33.1.`
- SDK Manager exited before license acceptance. This is a Java runtime mismatch, not an SDK archive integrity issue, NDK issue, Epic dependency issue, or DarkLab source compilation failure.

All preceding checks passed again: project checkout and 395 LFS assets, UE 4.19 source access, NDK r12b, complete selected Linux + Android dependencies (`29,915/29,915`, `REMAINING_MISSING_PATHS=0`), and LLVM/Clang/LLD 5.0.0.

Correction committed after this failure: insert an explicit Temurin JDK 17 setup step immediately before Android command-line tools installation. Keep the separate existing Temurin JDK 8 setup step after SDK installation, because UE 4.19's legacy Gradle 3.5 Android packaging environment still requires its own JDK8 stage. This separates the modern SDK Manager runtime from the legacy UE build runtime instead of trying to use one Java version for both.

The next run must verify SDK Manager starts under Java 17, accepts licenses, installs API 26 / Build Tools 26.0.2, and then switches to JDK 8 before Gradle and Android target compilation. No Android target compile or APK is claimed from run 51566045875.

Diagnostics artifact: [17760646157](https://github.com/h94687820/DarkLab-port/actions/runs/51566045875/artifacts/17760646157).


## 101. Android target compiled for both ABIs; deployment stopped on missing legacy SDK extras directory — 2026-12-24

Android workflow run [51566971449](https://github.com/h94687820/DarkLab-port/actions/runs/51566971449), job 159375914452, completed with failure during the final deployment/pre-APK preparation stage.

Verified successful work before the failure:
- Project checkout and all Git LFS assets passed validation.
- UE 4.19 source, NDK r12b, selected Linux + Android dependencies, Clang/LLD 5.0.0, Android SDK API 26 / Build Tools 26.0.2, JDK 8, and Gradle 3.5 were restored and verified.
- Android target build reached task [782/782]; both clang++ DarkLab-armv7-es2.so and clang++ DarkLab-arm64-es2.so completed.
- UBT proceeded into Deploying DarkLab Android Development and printed PREPARING TO MAKE APK, confirming that the C++ target compile/link stage advanced through both configured ABIs.

Exact fatal error:
System.IO.DirectoryNotFoundException: Could not find a part of the path '/home/runner/work/_temp/android-sdk/extras'.
The stack trace identifies UnrealBuildTool.AndroidAARHandler.AddRepositories, called while UE 4.19 prepares Android AAR imports during UEDeployAndroid.MakeApk. The modern SDK Manager installation supplied the required platform/build-tools/platform-tools but did not create the legacy top-level extras directory. UBT enumerates that directory without first checking whether it exists.

This is a legacy SDK layout compatibility issue during deployment preparation, not a DarkLab C++ compile failure. The run did not produce or verify an APK. Linker diagnostics for the prebuilt Google Play libgpg.a(.eh_frame) were non-fatal in this run because both ABI shared-library link tasks completed and UBT continued to deployment; keep them under observation, but do not misidentify them as the terminating error.

Workflow-only correction committed after this failure: after installing and verifying API 26 / Build Tools 26.0.2 / platform-tools, explicitly create and verify $SDK_ROOT/extras, and emit RESULT=UE419_LEGACY_ANDROID_SDK_LAYOUT_READY. This provides the legacy directory expected by UE 4.19 while leaving the SDK packages and project sources unchanged. The next run must verify this marker and proceed beyond AndroidAARHandler.AddRepositories; any subsequent error must be diagnosed from its own log rather than assumed.

Diagnostics artifact: [17762470979](https://github.com/h94687820/DarkLab-port/actions/runs/51566971449/artifacts/17762470979).

No APK or device test is claimed. master remains unchanged, PR #1 remains unmerged, Path B has not started, and no paid service was used.


## 102. Android APK packaging reached Gradle; JCenter dependency resolution failed — 2026-12-24

Run [51572385292](https://github.com/h94687820/DarkLab-port/actions/runs/51572385292), job 159393989375, completed with failure.

Verified progress:
- All setup stages passed, including UE 4.19 source, NDK r12b, selected Linux + Android dependencies, Clang 5.0.0, Android SDK API 26 / Build Tools 26.0.2, JDK 17 for sdkmanager, JDK 8 for UE 4.19, and Gradle 3.5.
- UBT completed Android target compilation/linking for both ARMv7 and ARM64; log reached tasks [781/782] and [782/782].
- The prior missing SDK extras directory issue is resolved: AndroidAARHandler enumerated project AAR repositories successfully and continued through native library staging.
- UBT generated Java/OBB support files, copied native libraries, and reached the final APK package operation.
- Gradle wrapper downloaded Gradle 2.14.1 successfully and started the project build.

Exact terminating error:
- Gradle failed configuring root project 'gradle'.
- Could not resolve com.android.tools.build:gradle:2.2.2.
- The generated legacy Gradle build searched only https://jcenter.bintray.com/ for this plugin and did not resolve it.
- This is a legacy Maven repository configuration/dependency resolution issue after successful native compilation and staging. It is not a C++ compile failure and not the earlier missing SDK extras failure.
- No APK was created or verified.

Important checkpoint limitation:
- This workflow uploaded only diagnostic logs and output listings. It did not upload the generated ARMv7/ARM64 shared libraries, intermediate Android APK staging directory, Gradle project, or the UE source/dependency workspace.
- GitHub-hosted runners are ephemeral; after this failed job ended, its filesystem was destroyed. Therefore this particular run cannot be resumed at the Gradle step and its compiled outputs cannot be recovered from the diagnostics artifact.
- For future attempts, add explicit build checkpoints: preserve verified Android ABI outputs and the staged Gradle/APK inputs as artifacts before invoking Gradle, and make the packaging/retry workflow download and reuse those checkpoints rather than recompiling C++ when only Java/Gradle packaging fails. Also correct the legacy Gradle repository configuration to resolve Android Gradle Plugin 2.2.2 from Google's Maven repository (using a Gradle-2.14.1-compatible Maven URL, not the newer google() DSL unless compatibility is verified).
- Evaluate Actions cache for reusable immutable engine/dependency/toolchain inputs, but do not assume the full expanded UE dependency tree fits GitHub cache limits. Keep large checkpoint artifacts scoped to only the necessary project outputs and packaging inputs, and validate artifact size/retention before depending on them.

No APK or device test is claimed. master remains unchanged, PR #1 remains unmerged, Path B has not started, and no paid service was used.


## 103. Same-run Gradle packaging recovery — 2026-12-24

The Android workflow now handles the known Android Gradle Plugin 2.2.2 / JCenter resolution failure without repeating the expensive native C++ build in a second run.

Recovery behavior:
- The normal UBT Android command runs once.
- Only if its log contains the exact failure "Could not find com.android.tools.build:gradle:2.2.2", the workflow locates the already-generated Gradle project at Intermediate/Android/APK/gradle.
- It adds Google's Maven repository URL https://dl.google.com/dl/android/maven2/ alongside the existing JCenter declarations in generated Gradle files, preserving JCenter for older dependencies.
- It verifies the exact AGP 2.2.2 POM is reachable, then reruns only :app:assembleDebug with the existing Gradle wrapper and staged native libraries. It does not rerun UE C++ compilation in this recovery branch.
- On success it copies the APK to artifacts/DarkLab-Android-Development.apk, validates package ID com.darklab.port, checks zip alignment, and verifies ARMv7 and ARM64 libUE4 entries before emitting DARKLAB_ANDROID_APK_ASSEMBLED_AND_VALIDATED.
- Other failure types are not masked; the workflow exits with the original build status.

This is an in-job checkpoint/retry: compiled native outputs and staged Java/Gradle project remain on the same runner while Gradle is retried. It avoids another 20–30 minute native build for this specific packaging error. It cannot resurrect files from historical completed runs because those runner disks were ephemeral and the previous workflow uploaded diagnostics only.

Next verification: check the new run for UE419_AGP_2_2_2_GOOGLE_MAVEN_VERIFIED, DARKLAB_GRADLE_RETRY_EXIT_CODE=0, and DARKLAB_ANDROID_APK_ASSEMBLED_AND_VALIDATED. No APK is claimed until those checks pass.

No change to master, PR merge, or Path B. No paid service used.


## 104. Android Gradle Plugin 2.2.2 repository diagnosis — 2026-12-24

Latest Android workflow run:
https://github.com/h94687820/DarkLab-port/actions/runs/51577945930

Job:
- ID: 159412538705
- Workflow compile/deploy step completed the Android native build for both configured ABIs.
- ARMv7 and ARM64 native shared libraries were copied into the generated Android staging tree.
- UE 4.19 reached its final APK packaging operation and launched the generated Gradle 2.14.1 wrapper.
- The failure remained at root Gradle classpath resolution: `com.android.tools.build:gradle:2.2.2`.
- The workflow's generated-build.gradle patch inserted Google Maven and Maven Central ahead of JCenter, but the direct Google Maven POM probe returned HTTP 404.
- The generated project file patched was `Intermediate/Android/APK/gradle/build.gradle`.
- The current workflow failed immediately after that 404 probe, so it did not retry Gradle against an alternative repository and did not create an APK.
- Diagnostics artifact ID: 17767149272. It contains logs only, not the generated native binaries or Gradle staging files.
- Runner is ephemeral; this run's compiled outputs and staging directory are no longer available.

Repository research:
- Public artifact metadata lists Android Gradle Plugin 2.2.2 as an old artifact associated with the historical BT AndroidTools Bintray repository, rather than confirming it exists at Google's current Maven endpoint.
- Search evidence: https://mvnrepository.com/artifact/com.android.tools.build/gradle/2.2.2
- Therefore, adding Google's Maven repository alone is not a valid fix for this specific version. Do not change the plugin version blindly: UE 4.19's generated Gradle project and Gradle 2.14.1 may depend on legacy compatibility.
- Next action: run a small, independent repository availability probe for the exact POM and JAR across candidate public mirrors/repositories. Record HTTP status and content type; accept a repository only if both POM and JAR are retrievable and the POM is valid XML. Only then update the generated Gradle buildscript repository list and rerun the full Android build.
- Do not repeat the 30+ minute engine/native build until a viable source for this exact plugin version has been confirmed.

Current conclusion: Android native compilation is proven for ARMv7 and ARM64 in this run; APK packaging remains blocked by unresolved retrieval of Android Gradle Plugin 2.2.2. No APK has been produced or device-tested.


## 105. Android Gradle Plugin 2.2.2 mirror probe passed and build workflow updated — 2026-12-24

Repository probe workflow:
https://github.com/h94687820/DarkLab-port/actions/runs/51585426461
- Job ID: 159437512506
- Conclusion: success.
- Artifact ID: 17768170550 (probe report only).
- Exact artifact checks:
  - `https://maven.aliyun.com/repository/public`: POM HTTP 200, 1,284 bytes, valid XML; JAR HTTP 200, 57,888 bytes, valid ZIP archive.
  - `https://maven.aliyun.com/repository/jcenter`: POM HTTP 200 and valid XML; JAR HTTP 200 and valid ZIP archive.
  - `https://repo.huaweicloud.com/repository/maven`: POM HTTP 200 and valid XML; JAR HTTP 200 and valid ZIP archive.
  - Google Maven and Aliyun Google-specific mirror returned 404 for this old AGP version.
  - Legacy Bintray AndroidTools URL returned 404.
- This confirms that the exact AGP 2.2.2 POM and JAR are retrievable from the three mirrors above; it does not yet prove all transitive dependencies resolve through them.

Android workflow changes:
- Added Aliyun public Maven and Huawei Cloud Maven as repositories before JCenter in the generated Gradle buildscript repository block.
- Added runtime verification of the AGP 2.2.2 POM as valid XML and JAR as a valid ZIP archive.
- Gradle retry remains packaging-only after UBT has compiled and staged the native ARMv7/ARM64 libraries.
- Did not upgrade AGP, Gradle wrapper, or change project engine version.
- Branch remains `ci/free-runner-preflight`; master and PR #1 remain untouched.
- New Android build triggered by workflow commits; must inspect its result before claiming packaging success.

Next validation:
- Confirm the generated Gradle file actually receives both mirror URLs as separate repository declarations.
- Confirm Gradle resolves AGP and its transitive dependencies.
- If packaging succeeds, validate APK package name, zipalign, and both ABI libraries, then upload the APK artifact.
- If it fails, inspect the next missing dependency and add only evidence-backed mirrors; do not blindly upgrade the old Android build stack.

Status: repository availability is proven; APK packaging and device testing are still pending.


## 106. Android Gradle retry blocked by missing Google Play Services AAR — 2026-12-24

Latest run:
https://github.com/h94687820/DarkLab-port/actions/runs/51585991722
- Job ID: 159439396883
- Conclusion: failure during final Gradle packaging retry.
- All preparation stages passed: project/LFS checkout, UE 4.19 source and selected dependencies, Clang 5.0, NDK r12b, Android SDK API26, JDK17/JDK8, and Gradle environment.
- UE 4.19 Android target reached the generated Gradle packaging stage after native ARMv7/ARM64 compilation/staging.
- The AGP 2.2.2 POM/JAR were successfully retrieved and validated from Aliyun.
- Gradle then failed resolving `com.google.android.gms:play-services-drive:11.0.4`; the missing AAR URL in the error was the Aliyun public mirror path. This shows the Aliyun mirror is not a complete source for Google's Play Services artifacts.
- Diagnostics artifact ID: 17770560857. No APK was produced.
- This failure does not establish a Path A runtime failure; Path A has not been tested on-device.

Corrective workflow update:
- Added Google's Maven endpoint `https://dl.google.com/dl/android/maven2` ahead of Aliyun/Huawei/JCenter in generated Gradle repository declarations. The explicit Maven URL form is used for compatibility with Gradle 2.14.1; no newer `google()` DSL is assumed.
- Added an exact runtime download and ZIP/AAR integrity check for `play-services-drive:11.0.4` from Google's Maven repository before retrying Gradle.
- Added a dedicated upload step for `artifacts/DarkLab-Android-Development.apk` when the APK validation path succeeds, so a future successful run will preserve the APK instead of losing it with the ephemeral runner.
- No AGP/Gradle upgrade, no engine version change, no master modification, no PR merge, and no Path B work.

Next checks:
- Verify the Google Maven AAR probe succeeds.
- Confirm Gradle resolves this and any further Google artifacts; fix only the next evidence-backed repository gap.
- Require `DARKLAB_ANDROID_APK_ASSEMBLED_AND_VALIDATED` and the APK artifact upload before reporting APK success.


## 107. Persistent Android Gradle packaging checkpoint and explicit NDK binding — 2026-12-24

Latest failed Android run:
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51591431303
- Job: 159457491987
- The Android C++ target completed for ARMv7 and ARM64 and reached Gradle packaging.
- The Google Maven Play Services AAR probe passed. The failure occurred later while Gradle configured `:app`.

Exact exception from the retained stack trace:
`java.lang.NullPointerException` in `com.android.build.gradle.internal.ndk.DefaultNdkInfo.findTargetPlatformVersionOrLower`, followed by `findLatestPlatformVersion`, `NdkHandler.getPlatformVersion`, and `NdkHandler.getSupportedAbis`. This narrows the failure to Android Gradle Plugin 2.2.2 discovering NDK platforms. It is not a DarkLab C++ compilation error. The log alone does not prove whether the generated `local.properties` omitted or misdirected `ndk.dir`; the next build will explicitly write and verify both `sdk.dir` and `ndk.dir` before invoking Gradle.

Persistent checkpoint design:
- New manual workflow: `.github/workflows/ue419-darklab-android-package-checkpoint.yml`.
- It accepts the run ID of a full Android build that uploaded `darklab-android-gradle-checkpoint`.
- It downloads the generated Gradle project, including staged native libraries, restores only the required NDK r12b, Android SDK API 26 / Build Tools 26.0.2, and JDK 8, rewrites runner-specific SDK/NDK paths, and runs `:app:assembleDebug`.
- It validates package ID `com.darklab.port`, zip alignment, and ARMv7/ARM64 `libUE4.so` entries before uploading the APK.
- This workflow was added in commit `2081220226491839bc43c314ceb9368ca57e63b7`; it is manual and does not start a build until a checkpoint run ID is supplied.

The main Android build workflow is being updated to:
1. Explicitly bind `sdk.dir` and `ndk.dir` to the verified toolchain paths before its same-run Gradle retry.
2. Save the entire generated `Intermediate/Android/APK/gradle` tree as a 14-day artifact even if Gradle fails, provided the wrapper exists.
3. Include staged `.so` libraries and checkpoint metadata in that artifact.

Expected recovery behavior: once a run uploads the checkpoint artifact, a subsequent Gradle-only failure can be retried with the package-checkpoint workflow without restoring UE source, downloading the multi-gigabyte dependency set, or recompiling the game. The checkpoint artifact is separate from diagnostics and must be verified to contain the Gradle wrapper, app project, and staged native libraries before relying on it.

No APK is claimed yet. No device test has occurred. `master` remains unchanged, PR #1 remains unmerged, Path B has not started, and no paid service was used.


Implementation commit and active verification:
- Main Android workflow checkpoint/NDK-binding change committed as `8dda5c91daf1b2d201686caefb01706f1517a177`.
- New full Android run: https://github.com/h94687820/DarkLab-port/actions/runs/51599150384
- Run ID: `51599150384`; job ID: `159483296172`.
- At report update time, the run was active during project checkout/LFS restoration. Checkpoint preparation and upload had not run yet.
- The workflow YAML was accepted by GitHub Actions and the Android job started. Final checkpoint availability and contents remain unverified until the run reaches the checkpoint-upload step.
- If the full build fails after the checkpoint is uploaded, launch the package-only workflow on branch `ci/free-runner-preflight` and supply this run ID. The package-only workflow is manual because no workflow-dispatch action is available through the connected GitHub interface.


## 108. First persistent checkpoint successfully created and package-only resume launched — 2026-12-24

Full Android build attempt:
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51599150384
- Conclusion: failure during the combined compile/package step.
- Crucially, the subsequent `Prepare persistent Gradle packaging checkpoint` and `Upload persistent Gradle packaging checkpoint` steps both completed successfully.
- Artifact: `darklab-android-gradle-checkpoint`
- Artifact ID: `17775770198`
- Size: 1,965,227,063 bytes (about 1.83 GiB); retained through 2027-01-07.
- This is a real checkpoint artifact, not only a diagnostics archive. It was uploaded from `Intermediate/Android/APK/gradle/`. Its internal contents will be validated by the package-only workflow before Gradle is run.

To start resuming without a second full UE build, the package-only workflow was updated to run automatically when its workflow file is pushed to `ci/free-runner-preflight`, using the saved run ID `51599150384`. The workflow remains manually dispatchable for later checkpoint runs.

Package-only run:
- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51603492933
- Run ID: `51603492933`
- Job ID: `159497785816`
- At report update time it was queued; artifact download and checkpoint validation had not yet been confirmed.

The full build failure is therefore recoverable from the saved packaging stage. No APK success is claimed until the package-only workflow validates and uploads it. No device test has occurred. `master` remains unchanged; PR #1 remains unmerged; Path B has not started.


## 109. Checkpoint package retry: local.properties line-ending defect (2026-12-24)
- Package-only run: https://github.com/h94687820/DarkLab-port/actions/runs/51603492933 (run 51603492933, job 159497785816).
- Successfully downloaded the 1,965,227,063-byte checkpoint; SHA-256 matched the saved artifact digest. Checkpoint validation passed and found 6 native .so files, including staged UE4 libraries.
- JDK 17, Android SDK API 26 / Build Tools 26.0.2, NDK r12b checksum validation, and JDK 8 setup all passed.
- Gradle stopped during project configuration because generated local.properties contained literal backslash-n characters between sdk.dir and ndk.dir. This caused AGP 2.2.2 to parse the SDK path as a combined, nonexistent directory. This is a packaging-workflow script defect, not a missing SDK/NDK or lost checkpoint.
- Corrected the Python writer in .github/workflows/ue419-darklab-android-package-checkpoint.yml to write actual newline characters between properties. The saved checkpoint run ID 51599150384 remains the input; no engine rebuild or dependency reacquisition is intended.
- Fix commit: 1de2dff2a34e616bf20b4246d0068c96eae374c. A new package-only run is triggered by this workflow-file change. No APK has been produced or tested yet.


## 110. Gradle checkpoint packaging succeeds; APK discovery/validation needs correction (2026-12-24)
- Package-only run: https://github.com/h94687820/DarkLab-port/actions/runs/51605017558 (run 51605017558, job 159502904872).
- The 1.965 GB checkpoint downloaded successfully and its SHA-256 digest matched. Checkpoint validation found 6 staged native .so files.
- JDK 17, Android SDK API 26 / Build Tools 26.0.2, NDK r12b checksum validation, and JDK 8 setup all passed.
- Gradle resolved the required Google Play Services and Android Support dependencies. The :app:assembleDebug task completed with BUILD SUCCESSFUL and CHECKPOINT_GRADLE_EXIT_CODE=0 (43.147 seconds).
- The workflow then exited with code 1 before the APK copy/badging/zipalign checks completed. The failure is after Gradle assembly, in the workflow's APK output discovery/validation shell sequence; the run did not upload an APK artifact. No claim of a validated APK is made.
- Updated the package-only workflow to enumerate Gradle output files, search for .apk files throughout the saved Gradle project (not only app/build/outputs), and print build output directories if no APK is found. This is a diagnostic hardening and recovery change; it reuses the same checkpoint and does not rebuild UE or reacquire dependencies.
- Workflow update commit: 435c54a7c2e3b6c9a63a7ae1bd9462882d6a6e36. A new package-only run is triggered by this workflow change.
- The generated APK has not yet been independently validated for package ID, zip alignment, or both ABI libraries, and no device test has occurred. master remains unchanged; PR #1 remains unmerged; Path B has not started.


## 111. Gradle assembleDebug succeeds but APK is not in the expected output tree (2026-12-24)
- Package-only run: https://github.com/h94687820/DarkLab-port/actions/runs/51606149985 (run 51606149985, job 159506634572).
- Checkpoint download, integrity/contents validation, JDK 17, Android SDK API 26 / Build Tools 26.0.2, NDK r12b, and JDK 8 all passed.
- Gradle completed :app:packageDebug and :app:assembleDebug with BUILD SUCCESSFUL; exit code 0.
- Despite successful task completion, app/build/outputs contained only the manifest merger report and no .apk. The workflow's full Gradle-root search therefore found no APK. This is not a Gradle compilation or dependency-resolution failure; it is an output-location/packaging configuration issue that remains unresolved.
- Updated the package-only workflow to search the entire GitHub Actions workspace for APK/AAB outputs, and if none are found, emit a detailed inventory of app/build files plus Gradle output-related configuration. This will determine whether UE's generated Gradle project directs package output outside the Gradle root or whether the legacy task completed without emitting an artifact.
- Workflow change commit: 371c71b3b64231c82b79eb4eba112085c605d5c4. A new package-only run is triggered from the same 1.965 GB checkpoint; no UE source/dependency rebuild is intended.
- No APK artifact has been produced for download or validated; no device test. master remains unchanged, PR #1 remains unmerged, Path B has not started.


## 112. Checkpoint packaging retry: Gradle succeeded; APK discovery script syntax fixed

- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51607786161
- Checkpoint artifact download and SHA-256 verification succeeded; six staged native .so files were present.
- JDK 17, Android SDK API 26 / Build Tools 26.0.2, checksum-verified NDK r12b, and JDK 8 setup all succeeded.
- Gradle :app:assembleDebug completed with BUILD SUCCESSFUL and exit code 0.
- The post-build APK discovery command failed to parse because the shell find grouping parentheses were double-escaped in the YAML script. Consequently the workspace-wide APK search did not execute, and no APK validation/upload occurred in this run.
- Corrected the find expression to use shell grouping escapes and committed the fix on ci/free-runner-preflight: b9fb041058c45643199765815d7fdd327d32d3c6.
- A new checkpoint-only packaging run is triggered by the workflow update. APK existence and validity remain unconfirmed until that run completes.


## 113. First Android APK successfully packaged from persistent checkpoint

- Package-only workflow run: https://github.com/h94687820/DarkLab-port/actions/runs/51608242879
- Run ID: 51608242879; job ID: 159513699013; conclusion: success.
- Reused and verified the saved Gradle checkpoint; downloaded artifact digest matched the recorded SHA-256. JDK 17, Android SDK API 26 / Build Tools 26.0.2, checksum-verified NDK r12b, and JDK 8 setup succeeded.
- Gradle :app:assembleDebug completed with BUILD SUCCESSFUL.
- Discovered APK: Binaries/Android/DarkLab-armv7-es2.apk.
- APK metadata verified by aapt: package com.darklab.port, versionCode 1, versionName 0.0.5.7.
- zipalign -c 4 completed successfully.
- APK archive contains lib/armeabi-v7a/libUE4.so; the generated APK reports only native-code: armeabi-v7a. It does NOT contain an arm64-v8a UE4 library. Treat this as an ARMv7-only development APK, not a universal ARMv7+ARM64 package.
- Uploaded artifact: darklab-android-development-apk, artifact ID 17777582373, size 44,080,705 bytes, SHA-256 of artifact archive 804d09d15b57fee3692d9b3394dc466b17a980bd41aae09bba0d86cc4e2d1f4f, expires 2027-01-07T14:51:12Z.
- Download page: https://github.com/h94687820/DarkLab-port/actions/runs/51608242879/artifacts/17777582373
- This confirms a structurally validated ARMv7 APK was produced and uploaded. It has NOT been installed or launched on a physical Android device; Path A remains untested. Need separately produce/verify an ARM64 APK before assuming compatibility with 64-bit-only devices.


## 114. APK payload audit: generated APK is an incomplete launcher/native shell, not a full game package

- Downloaded and inspected the actual uploaded APK artifact (artifact 17777582373), rather than relying only on the Actions upload metadata.
- The APK itself is 44,929,464 bytes. Its archive contains Android resources, classes.dex, and four ARMv7 native libraries. The largest entry is `lib/armeabi-v7a/libUE4.so` at 123,245,636 uncompressed bytes.
- APK archive inventory contains no `assets/` payload, no `.pak`, `.obb`, `.ucas`, `.utoc`, `.uasset`, or `.umap` files, and no ARM64 library. Thus the APK does not contain the project's cooked game content and is not a complete playable game delivery.
- The original UBT/Android packaging log reported `bPackageDataInsideApk = True` and looked for `Saved/StagedBuilds/Android.obb`, with destination `Intermediate/Android/APK/assets`; however the produced APK contains no assets directory or OBB/Pak payload. The OBB file's actual existence/content at staging was not proven by that log excerpt.
- The Git repository does contain a `Content/` tree (384 entries observed, including maps, Blueprints, audio and other assets), so the missing content in APK is a packaging/staging issue, not evidence that the source project has no content.
- Corrected interpretation: the uploaded 44.9 MB file proves that the Android launcher/native library APK can be assembled and structurally checked. It does NOT prove a complete game APK, successful game launch, or Path A functionality. Do not ask the user to install this as a playable build yet.
- Next technical task: inspect the Android staging/OBB generation path, verify that `Saved/StagedBuilds/Android.obb` (or the expected cooked `.pak` payload) is created and non-empty, preserve it in the checkpoint, then package it and validate that the final APK or separate expansion file contains the cooked game assets. Continue to preserve ARM64 as a separate outstanding requirement.


## 115. Root cause identified and Android Cook/Stage pipeline added

- Audited the uploaded APK artifact itself: the 44.9 MB APK contained the Android shell and ARMv7 native library, but no cooked `.pak`/OBB assets. It is not a complete playable game package.
- Confirmed the current Android workflow only invoked `Build.sh DarkLab Android Development`; this compiles native targets and reaches legacy Gradle packaging, but does not invoke Unreal Automation Tool's `BuildCookRun` cook/stage pipeline.
- Project settings already request `bPackageDataInsideApk=True`, `UsePakFile=True`, and list `/Game/Maps/TestMap` plus `/Game/Maps/MenuMap` in `MapsToCook`. The issue is that these settings were never acted on by a CookRun operation.
- Added a dedicated `RunUAT.sh BuildCookRun` step to `.github/workflows/ue419-darklab-android-build.yml` on branch `ci/free-runner-preflight`, commit `f0818a831d256438f4808dd658bdde5c4ba77965`. It runs Android Development `-build -cook -stage -pak -skippackage`, then requires a non-empty `.pak` or `.obb` payload larger than 1 MiB and uploads `Saved/StagedBuilds/` as artifact `darklab-android-cooked-content`.
- This is a workflow change only. Cook/stage success, payload existence, payload integration into APK, and device execution remain unverified until the new Actions run completes.
- Existing APK artifact remains incomplete and must not be treated as a playable build. ARM64 APK also remains outstanding.


## 116. Android build retry failure diagnosed; cook checkpoint made failure-resilient (2026-12-24)

- Full Android workflow run: https://github.com/h94687820/DarkLab-port/actions/runs/51609330893 (run 51609330893, job 159517382878).
- UE 4.19 source/dependency restoration, Android SDK/NDK/JDK setup, and Android native compilation reached the final ARMv7 and ARM64 link steps. The generated Gradle packaging retry failed because the Python writer emitted literal `\\n` text instead of actual line breaks in `Intermediate/Android/APK/gradle/local.properties`. AGP consequently interpreted the SDK path as a combined SDK+NDK path and reported that the SDK directory did not exist.
- The workflow's original Cook/Stage step was skipped because it only ran after complete success of the native/Gradle build step. Therefore this run did not create or upload cooked game data.
- Persistent Gradle checkpoint upload did succeed: artifact ID 17779703743, size 1,965,227,063 bytes, download page https://github.com/h94687820/DarkLab-port/actions/runs/51609330893/artifacts/17779703743. This preserves the generated Gradle project and staged native libraries; it does not contain cooked game assets.
- Corrected the Python writer to use actual newline characters between `sdk.dir` and `ndk.dir`.
- Changed Cook/Stage to run with an always condition when the engine source and project are present, even if the Gradle packaging retry failed. Added guards so it safely skips only when the engine/project were not restored.
- Changed cooked-content checkpoint upload to run on failure as well as success, and to preserve both `Saved/StagedBuilds/` and `Saved/Cooked/` plus cook logs/inventory when present. This captures partial Cook output if UAT fails midway, not only a completed payload.
- Added Cook/Stage diagnostics to the always-run diagnostics artifact.
- Workflow fix and failure-resilient checkpoint commit: 7c2ce579d7051d7ef13243ed3dc3743a2f80f6ef.
- The push triggers a fresh workflow run. The corrected Gradle retry, Cook/Stage execution, partial cooked-data upload, and final payload packaging are not yet verified. No complete playable APK or device test is claimed.


## 117. Complete Android Compile checkpoint and restore path (2026-12-24)

- Android workflow run 51618195471 failed after the UE Android target build took 1,771.45 seconds (29 minutes 31 seconds). The native target had progressed far enough to generate Gradle staging, but the Gradle retry still searched only the retired JCenter URL for Android Gradle Plugin 2.2.2. This is a packaging/repository failure after the long compile, not evidence that the native compile itself took no effect.
- The run uploaded a Gradle checkpoint artifact (ID 17784121022, 2,387,084,727 bytes) containing the generated Gradle project and staged libraries (18 .so files). This is useful but does not represent the complete set of compile intermediates.
- Added an always-run snapshot immediately after the Compile DarkLab Android Development target step. It inventories and uploads Binaries/Android/, Intermediate/Android/, Intermediate/Build/Android/, Saved/Logs/, and checkpoint metadata/inventory as darklab-android-compile-checkpoint, retention 14 days, compression level 0. The upload condition allows partial outputs to be preserved when the compile step fails.
- Updated the package-from-checkpoint workflow to restore darklab-android-compile-checkpoint from the selected source run ID in addition to the Gradle checkpoint, before packaging.
- Workflow changes committed on ci/free-runner-preflight. The artifact upload and restore path have been configured but remain unverified until the next workflow execution produces and downloads the new artifact. The existing 51618195471 run predates this change and cannot retroactively provide the new full checkpoint.
- The 29-minute compile duration was observed in the run log (Total build time: 1771.45 seconds); the goal of this checkpoint is to avoid repeating that work after later packaging failures. It does not guarantee that UBT will skip recompilation unless the restored intermediates and timestamps are accepted by the next build invocation; packaging-only continuation should use the saved Gradle project and native libraries.


## 118. Android compile checkpoint first successful upload (2026-12-24)

- Run 51624485354 produced and uploaded `darklab-android-compile-checkpoint` successfully. Artifact ID 17785547198, size 10,042,219,359 bytes (~9.35 GiB), SHA-256 `e89cd7e6f8737c420b099ec320a3b9192c1edea866feadf45571fb755de2c5cc`, expiry 2027-01-07. The snapshot step and upload step both completed successfully. This is the first verified full compile snapshot in this workflow.
- The same run's native Compile step failed, so the checkpoint contains the files available at failure time; it must not be described as a clean successful Android target build. The 10 GB artifact is nonetheless preserved for reuse/inspection.
- The package-from-checkpoint run 51624491761 failed because its workflow still referenced old run ID 51599150384, where `darklab-android-compile-checkpoint` did not exist. This was a wrong source-run selection, not a corrupt artifact.
- Updated `.github/workflows/ue419-darklab-android-package-checkpoint.yml` default/source run ID to 51624485354 so subsequent package runs retrieve the new snapshot. The package workflow's restoration path remains to be validated against the 10 GB artifact.
- In run 51624485354, Cook and stage step reports success, but the cooked-content upload was skipped by its condition; investigate exact output and conditions before claiming cooked assets are saved. Gradle checkpoint upload was still in progress at time of report update.


## 119. Fix false failure after successful Android native compile and Gradle retry (2026-12-24)

- Inspection of run 51624485354 logs confirms Android UBT target build spent 1,453.79 seconds and reached the legacy Gradle packaging phase. Initial Gradle attempt failed because generated Gradle project still resolved AGP 2.2.2 only from retired JCenter.
- The workflow's in-place repository patch worked: retry `./gradlew :app:assembleDebug` completed `BUILD SUCCESSFUL` with exit code 0 in 42.613 seconds.
- The enclosing Compile step nevertheless returned failure because its APK discovery was restricted to `$GRADLE_ROOT/app/build/outputs`. This path assumption is wrong for this UE4.19 packaging layout; the earlier checkpoint packaging workflow successfully discovered the APK with a workspace-wide search, including `Binaries/Android/DarkLab-armv7-es2.apk`.
- Patched `.github/workflows/ue419-darklab-android-build.yml` to search the entire workspace for APK files after a successful Gradle retry, print a discovery inventory, and only fail if no APK exists. Package name, zipalign, and native library checks remain mandatory.
- The full Android compile checkpoint artifact from run 51624485354 was successfully uploaded (ID 17785547198, 10,042,219,359 bytes). The Gradle checkpoint was also uploaded (ID 17786660101, 2,387,085,603 bytes). These preserve the previous work.
- The source workflow change is committed to `ci/free-runner-preflight`; a new run must confirm the corrected end-to-end step. This fix addresses the observed false failure after successful Gradle retry; it does not yet establish Cook/Stage success or a playable full-content APK.


## 120. منع إعادة Compile تلقائياً والتحول إلى الاستعادة من Checkpoint

- في 2026-12-24 تم التحقق من تشغيل Actions رقم [51629940232](https://github.com/h94687820/DarkLab-port/actions/runs/51629940232).
- التشغيل بدأ من Workflow البناء الكامل، وكانت خطوة `Compile DarkLab Android Development target` في حالة `in_progress`، رغم وجود Checkpoint سابق.
- السبب: تعديل Workflow البناء نفسه كان ضمن مسارات `push`، لذلك أدى كل تعديل عليه إلى تشغيل البناء الكامل تلقائياً.
- تم تعديل `.github/workflows/ue419-darklab-android-build.yml` في commit `15ab8cec636a8af7e958471eb3e53bcc97720515` لإزالة trigger التلقائي `push` والإبقاء على `workflow_dispatch` فقط. هذا يمنع التعديلات المستقبلية من إطلاق Compile طويل دون قصد.
- نقطة الحفظ السابقة ما زالت هي المصدر المعتمد للاستئناف: run `51624485354`، artifact `darklab-android-compile-checkpoint` (10,042,219,359 bytes) وartifact `darklab-android-gradle-checkpoint` (2,387,085,603 bytes).
- Workflow الاستعادة/التغليف المنفصل هو `.github/workflows/ue419-darklab-android-package-checkpoint.yml`، ويجب أن يستعيد الـ artifacts من run `51624485354` دون استدعاء Build.sh أو إعادة Compile.
- لا يملك اتصال GitHub المتاح إجراء Cancel workflow run؛ لذلك لم يتم تأكيد إيقاف التشغيل الجاري `51629940232` من طرف المساعد. يمكن إلغاؤه يدوياً من صفحة التشغيل.
- لا يعني نجاح استعادة checkpoint أو Gradle packaging أن اللعبة الكاملة جاهزة؛ يجب لاحقاً إكمال Cook/Stage والتحقق من وجود محتوى اللعبة (.pak/.obb) قبل تسليم APK قابل للعب.



## 121. إنشاء مسار Cook مستقل يستعيد نقاط الحفظ ولا يعيد Compile Android (2026-12-24)

- تمت مراجعة التشغيل 51629940232 وسجلاته. خطوة استعادة مصدر Unreal Engine والاعتماديات اكتملت بنجاح في ذلك التشغيل، لكن فحص Cook كان يستخدم `test -x RunUAT.sh`؛ أي أنه اشترط أن يكون السكربت قابلاً للتنفيذ مباشرة. هذا الشرط لم يتحقق، فتم تخطي Cook مع `exit 0` رغم أن ملف المشروع ومصدر المحرك كانا موجودين. لذلك لم ينشأ أي Cooked Content.
- أُنشئ Workflow مستقل `.github/workflows/ue419-darklab-android-cook-checkpoint.yml` على فرع `ci/free-runner-preflight`، commit `1c2b600f0b82ecebe49c1ee9df7649d6b28a8ddf`، ثم ضُبط trigger محدود لتشغيل هذا الـWorkflow وحده عند تعديل ملفه، commit `1a0c18afd5d902ac442665c4882d5d67f6653a74`.
- الـWorkflow يستعيد من التشغيل 51629940232 نقطتي `darklab-android-compile-checkpoint` (10,042,208,859 bytes) و`darklab-android-gradle-checkpoint` (2,387,077,773 bytes)، ويتحقق من وجود ملفات Android native وملفات Gradle قبل المتابعة. لا يستدعي `Build.sh DarkLab Android` ولا يعيد Compile Android.
- تم تصحيح فحص UAT إلى التحقق من وجود `RunUAT.sh` كملف ثم تشغيله صراحة عبر `bash`، بدلاً من شرط executable الذي تسبب في التخطي السابق. لم يعد هناك مسار نجاح يسمح بتخطي Cook عند غياب المتطلبات؛ الفحوص تفشل صراحة.
- بعد استعادة المصدر والاعتماديات، يبني الـWorkflow هدف Linux `UE4Editor` فقط عند غياب `UE4Editor-Cmd`، وهو محرك المضيف المطلوب لتشغيل Cook. ثم يشغّل UAT مع `-cook -stage -pak -skipbuild -skippackage` حتى لا يعيد بناء هدف Android أو APK، ويشترط ملفات PAK/OBB فعلية أكبر من 1 MiB مع حفظ SHA-256.
- قيد مهم: نقاط الحفظ الحالية لا تحتوي شجرة مصدر Unreal Engine أو حزم GitDependencies؛ كانت هذه الملفات على runner مؤقت وانتهت بانتهاء التشغيل. لذلك لا يمكن استعادة هذه المكونات من Checkpoint Android، ويظل تنزيل مصدر المحرك واعتماديات Linux+Android (المجموعة المحددة سابقاً 6.108 GiB مضغوطة) ضرورياً لهذه المرحلة. التوفير المؤكد هو تخطي إعادة Compile DarkLab Android الطويل، لا إلغاء اعتماديات المحرك التي يحتاجها UAT.
- لم يتم بعد تأكيد نجاح استعادة نقاط الحفظ في الـWorkflow الجديد أو بناء UE4Editor-Cmd أو إنتاج PAK/OBB؛ تُسجل النتائج بعد انتهاء التشغيل وفحص السجلات والـartifacts.

## 122. إصلاح تمرير رقم تشغيل نقطة الحفظ في مسار Cook (24 ديسمبر 2026)

- التشغيل الفاشل: [51634935218](https://github.com/h94687820/DarkLab-port/actions/runs/51634935218).
- نجحت استعادة مشروع DarkLab وملفات LFS، واستعادة مصدر UE 4.19 والاعتماديات وأدوات Android/Java.
- فشل أول تنزيل لنقطة الحفظ `darklab-android-compile-checkpoint` برسالة GitHub Actions: `Unable to download artifact(s): Not Found`. لذلك تخطت المراحل اللاحقة ولم يبدأ فحص نقاط الحفظ أو بناء UE4Editor-Cmd أو Cook.
- فحص API أكد أن نقطة الحفظ ليست مفقودة أو منتهية: artifact ID `17787977383`، الحجم `10,042,208,859` bytes، `expired=false`، وتنتهي في 2027-01-07. نقطة Gradle موجودة أيضاً: artifact ID `17787457731`، الحجم `2,387,077,773` bytes.
- السبب: التشغيل السابق بدأ تلقائياً بواسطة حدث `push`، وفي هذه الحالة تكون `inputs.checkpoint_run_id` فارغة. كان `actions/download-artifact` يحاول تنزيل artifact من تشغيل Cook الحالي بدلاً من تشغيل checkpoint الأصلي.
- الإصلاح في commit `208a05c70d9d819bb196defda5ccc7116c8e12dd`: أضيف fallback صريح إلى `51629940232` في خطوتي تنزيل Compile وGradle، مع الإبقاء على إمكانية تمرير رقم تشغيل آخر عند التشغيل اليدوي.
- هذا تعديل لسطر اختيار مصدر الـ artifacts فقط. لم يُعد Compile Android، ولم يبدأ Cook بعد، ولا يوجد حتى الآن APK كامل بمحتوى اللعبة. يجب التحقق من نجاح استعادة النقطتين في التشغيل التالي قبل المتابعة.


## 123. Cook checkpoint restore validation failure and diagnostic revision (2026-12-24)

- Cook checkpoint workflow run: `51636653632`; job `159608909704`; final conclusion: failure.
- Project checkout and all 395 Git LFS payloads passed validation.
- Unreal 4.19 source checkout, selected Linux + Android dependency acquisition, and Clang 5.0 setup passed; GitDependencies postcheck reported `REMAINING_MISSING_PATHS=0`.
- Android SDK API 26 / Build Tools 26.0.2, NDK r12b, JDK 17 and JDK 8 setup passed.
- The Android compile checkpoint artifact (ID `17787977383`, approx. 10.04 GB) downloaded successfully; its SHA-256 matched the expected digest `8af1a17d50f0c15702d68280c2352f2a3f9e6b1ae9cc563fc416c9fdf37b1d46`.
- The Gradle checkpoint artifact (ID `17787457731`, approx. 2.39 GB) downloaded successfully; its SHA-256 matched `4d47f6c917fa55e9fed7fa4a426b094170df425cd45a0e35fc157fe982b4fe89`.
- Failure occurred in the checkpoint validation step, before Linux `UE4Editor-Cmd` build and before UAT Cook. Steps 11–13 (editor build, cook, cooked payload upload) were skipped. No PAK/OBB was produced in this run; no Android compile was rerun.
- The failure happened before the validation script printed `RESTORED_ANDROID_NATIVE_LIBRARIES`; therefore the first likely failed assertion is the expected `Binaries/Android` directory, but the exact missing path has not yet been conclusively identified. The prior successful source run `51629940232` recorded 4 files in `Binaries/Android`, 5,932 files in `Intermediate/Android`, and 5,062 files in `Intermediate/Build/Android`.
- Workflow commit `78274f8e6c17d8381b30afb78f2c69554dd69e15` replaces the opaque validation with explicit workspace-root, checkpoint metadata, shared-library inventory, and required-path diagnostics. The next run is diagnostic only at this stage; it must identify the extraction layout before any path normalization or build continuation is attempted.
- No change to `master`, no merge of PR #1, and no Path B work.


## 124. Corrected diagnosis: UAT path check is the actual blocker; lightweight source inspection added (2026-12-24)

- Cook diagnostic run `51652076774`, job `159660320935`, failed at step 10, `Diagnose and validate restored checkpoints`.
- The full job log confirms:
  - Project checkout and all 395 LFS payloads passed.
  - UE source checkout commit was `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`.
  - NDK r12b, official Epic selected dependencies (29,915 paths; missing 0), and host Clang 5.0 passed.
  - Both Android checkpoint artifacts downloaded and passed their artifact SHA-256 checks.
  - The restored workspace contains non-empty `Binaries/Android/DarkLab-armv7-es2.so` (914,510,744 bytes) and `Binaries/Android/DarkLab-arm64-es2.so` (937,769,808 bytes), plus Gradle/native libraries.
  - The first failing assertion is specifically `MISSING_FILE=.../Engine/Build/BatchFiles/RunUAT.sh`. The script exits immediately there. This is not a missing Android binary or checkpoint extraction failure.
- Earlier diagnostic output used an overly broad search and made the checkpoint layout appear suspect; that interpretation is corrected here. The Android native outputs are present.
- No Linux `UE4Editor-Cmd` build or Cook was attempted in this run; no PAK/OBB was created; Android C++ was not rebuilt.
- Added lightweight workflow `.github/workflows/ue419-source-uata-path-diagnostic.yml` in commit `e6aa683b98932b903755b2c00384317bd904d259`. It checks the official UE 4.19 tag's Git tree, BatchFiles directory and all UAT/AutomationTool candidates without downloading the 6.1 GiB dependency payload or running any build.
- Next step: inspect the diagnostic artifact, determine whether RunUAT is absent from the release tag, located elsewhere, or omitted by the checkout behavior. Only then adjust the UAT invocation/path. Do not restart the full Cook workflow until this is known.


## 125. نجاح فحص مصدر UAT الرسمي وتضييق سبب غياب الملف من مجلد العمل (2026-12-24)

- نجح التشغيل التشخيصي الخفيف [51655960438](https://github.com/h94687820/DarkLab-port/actions/runs/51655960438)، Job `159673270490`، دون تنزيل اعتماديات Unreal أو تنفيذ أي بناء.
- أكد `git ls-tree -r HEAD` أن الإصدار الرسمي `4.19.0-release`، commit `8e4560b8c22b309e73ff0ce90377742c3dfe13cc`، يحتوي المسار الدقيق `Engine/Build/BatchFiles/RunUAT.sh`.
- أكد فهرس المصدر وجود ملفات AutomationTool ومشروعه `AutomationTool.csproj` وملف `BuildCookRun.Automation.cs`، كما أظهر أن مجلد `Engine/Build/BatchFiles` موجود.
- لكن قائمة الملفات الفعلية في مجلد العمل لم تعرض `RunUAT.sh`، وكذلك بحث الملفات لم يعثر عليه؛ بينما أظهر Git tree أنه tracked. كما أظهر الفحص أن الـworktree ليس sparse checkout.
- النتيجة: السكربت ليس غائباً عن إصدار Epic، والمشكلة تقع بين Git tree ومحتوى worktree بعد checkout. لم يثبت بعد إن كان السبب نوع Git entry (مثل symlink) أو checkout/materialization؛ يلزم فحص mode وblob target قبل اختيار الإصلاح.
- لم يتم بناء `UE4Editor-Cmd` أو تشغيل Cook/Stage في هذا الفحص، ولم ينتج PAK/OBB أو APK جديد. لم تتم إعادة Compile Android.
- الخطوة التالية: فحص `git ls-tree` mode و`git cat-file` للمدخل نفسه، ثم استعادة المسار الصحيح أو إصلاح checkout في Workflow Cook. لا نعيد تشغيل Cook الثقيل قبل تثبيت هذا الإصلاح.


## 126. تصحيح قراءة سجل UAT وإضافة استعادة موثوقة للسكربت (2026-12-24)

- عند إعادة قراءة سجل التشغيل التشخيصي 51655960438 كاملاً، تبيّن أن الملف Engine/Build/BatchFiles/RunUAT.sh كان موجوداً فعلياً في مجلد العمل، بحجم 3,137 bytes. كما ظهر في Git tree وفي قائمة find. لذلك فإن الاستنتاج في القسم 125 بأن الملف لم يُستعد إلى worktree كان قراءة غير دقيقة للسجل، وتم تصحيحها هنا.
- يبقى الفشل السابق في Cook run 51652076774 موثقاً كما هو: خطوة التحقق في ذلك التشغيل لم تجد المسار المتوقع. لكن فحص المصدر المستقل لا يثبت أن checkout نفسه يترك الملف مفقوداً؛ يجب تحديد ما إذا كان يختفي في مرحلة لاحقة من تجهيز المحرك أو أن اختلافاً في بيئة التشغيل يفسر النتيجة.
- أضيف إلى .github/workflows/ue419-darklab-android-cook-checkpoint.yml فحص بعد اكتمال GitDependencies: يطبع Git tree entry وحجم blob، ويتحقق من وجود السكربت، ويستعيده من HEAD إذا كان مفقوداً، ثم يقارن SHA-256 للملف مع blob الأصلي. هذا يجعل فشل هذه المرحلة صريحاً وقابلاً للتشخيص قبل الانتقال إلى SDK أو checkpoint أو بناء UE4Editor-Cmd.
- Workflow التعديل commit b6343fba89c81aff18d9bf691916c75557ff2562، وبدأ التشغيل 51656537484. عند تسجيل هذا القسم كان التشغيل في حالة queued؛ لم يتم بعد التحقق من نتيجة فحص UAT، ولم يبدأ بناء UE4Editor-Cmd أو Cook، ولا يوجد PAK/OBB جديد.
- لم تتم إعادة Compile Android، ولم يتغير master، ولم يُدمج PR #1، ولم يبدأ Path B.


## 127. تحديد سبب فشل Cook checkpoint بعد نجاح UAT integrity (2026-12-24)

- التشغيل 51656537484 استعاد اعتماديات Unreal كاملة (29,915 مساراً، `REMAINING_MISSING_PATHS=0`) وتحقق من `RunUAT.sh` بنجاح: Git blob size 3,137 bytes وSHA-256 متطابق. كما نجح تنزيل وفحص نقطتي حفظ Android وGradle.
- سبب الفشل كان في خطوة `Diagnose and validate restored checkpoints`: افترضت أن سكربت UAT موجود في المسار المطلق `$RUNNER_TEMP/ue419/Engine/...` دون اكتشاف جذر المصدر الفعلي. لذلك أعطت `MISSING_FILE` رغم نجاح فحص سلامة الملف في مرحلة سابقة. لم يبدأ بناء UE4Editor-Cmd أو Cook.
- أصلح workflow commit `9bc87c1d09a8c9b03c2be5bd0e092d142960555c` بحيث يبحث عن `RunUAT.sh` داخل `$RUNNER_TEMP/ue419`، ويستنتج جذر UE من المسار الفعلي، ثم يتحقق من وجود `Build.sh` بجانبه. يمنع ذلك افتراض مسار غير مثبت.
- لم يُنتج PAK/OBB، ولم تتم إعادة Compile Android، ولم يتغير master، ولم يدمج PR #1، ولم يبدأ Path B. يجب التحقق من التشغيل الجديد قبل متابعة بناء UE4Editor-Cmd وCook.

## 128. Cook checkpoint run 51659586054 — root-resolution bug and correction

- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51659586054
- The project checkout and all 395 Git LFS payloads passed.
- The UE 4.19 source checkout, selected Linux + Android dependency restoration, Android SDK/NDK/JDK setup, and both saved Android compile/Gradle checkpoint restorations passed.
- The restored ARMv7 and ARM64 Android shared libraries were present and non-empty.
- The UAT launcher was found under the actual source checkout path.
- The diagnostic step failed because the shell formatted the candidate path using a printf format containing a double-escaped newline. This appended the literal characters `\n` to the script path, so deriving the UE root from that string failed.
- No UE4Editor-Cmd build or Android Cook/Stage ran; no PAK/OBB was produced. The Android compile checkpoint was not rebuilt.
- Corrected workflow commit: `fcd897a7d6b84a86612f4bc4e94f0fdf4bed28c9`.
- The resolver now uses Bash `mapfile` to collect candidate paths as array entries, requires exactly one candidate, and strips the exact `/Build/BatchFiles/RunUAT.sh` suffix using a guarded case statement. This avoids printf newline escaping and rejects unexpected paths.
- Next step: validate the newly triggered Cook workflow through UE root validation, then build only the Linux UE4Editor-Cmd host if needed and proceed to Cook/Stage.

## 129. Cook checkpoint run 51662235894 — Linux editor build succeeded; executable-name check failed

- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51662235894
- Project checkout and all 395 LFS assets passed.
- UE source/dependency restoration, Android SDK/NDK/JDK setup, and both Android compile/Gradle checkpoint restorations passed.
- Restored Android native libraries and Gradle project validation passed.
- The Linux `UE4Editor` host target build completed successfully: exit code 0, all 1,390 build actions completed, total build time 3,197.24 seconds.
- The workflow then failed at a strict executable-path assertion expecting `Engine/Binaries/Linux/UE4Editor-Cmd`. The build command was `Build.sh UE4Editor Linux Development`; it may emit the editor binary as `UE4Editor`, so the workflow did not yet verify/discover the actual output. Cook/Stage was skipped and no PAK/OBB was generated.
- No Android C++ compile was repeated; the saved checkpoint remained the source of the Android shared libraries.
- Workflow correction commit: `6d5a4c79f21e6b8fde97551a4c221139a8459153`.
- The editor step now accepts either `UE4Editor-Cmd` or `UE4Editor`, prints executable outputs, creates a temporary `UE4Editor-Cmd` symlink when only `UE4Editor` exists, and runs `-version` before declaring the host editor ready.
- Next step: validate editor executable resolution, then proceed to UAT Cook/Stage. The next run may rebuild UE4Editor if the runner is fresh; the current workflow does not yet persist the Linux host editor binary as a checkpoint.



## 130. Cook checkpoint run 51746591091 — host editor built; output path assumption corrected (2026-12-25)

- Run: https://github.com/h94687820/DarkLab-port/actions/runs/51746591091
- Project checkout, all LFS assets, UE 4.19 source/dependency restoration, Android toolchain setup, and both saved Android compile/Gradle checkpoints succeeded.
- Checkpoint validation completed successfully. No Android C++ recompilation occurred.
- The Linux UE4Editor host target build succeeded: exit code 0, all 1,390/1,390 actions completed, total build time 1,932.01 seconds.
- The workflow failed immediately after the build because its executable inspection used `$RUNNER_TEMP/ue419/Engine/Binaries/Linux`. The repository checkout is rooted at `$RUNNER_TEMP/ue419/Engine`, while Unreal's engine binaries are under the nested engine directory `$RUNNER_TEMP/ue419/Engine/Engine/Binaries/Linux`. Therefore the inspected directory did not exist; this is a path-resolution error after a successful host build, not a compiler or linker failure.
- UAT Cook/Stage was skipped; no PAK/OBB was produced in this run. The Linux editor build output was not uploaded as a reusable artifact, so this run's runner termination discarded it.
- Workflow correction commit: `18e85a881c09eb4923d22f47bb1a97879dea95b8`. The editor-output inspection and the Cook prerequisite now point to the nested `Engine/Engine/Binaries/Linux` directory.
- Next step: verify the discovered executable and run its version check, then proceed to Cook/Stage. Keep the Android compile checkpoint unchanged; do not repeat Android C++ compilation.
- No changes to `master`, no PR #1 merge, and no Path B work.



## 131. Preventive audit of the active Cook workflow — preliminary static review (2026-12-25)

- Audited the complete current workflow `.github/workflows/ue419-darklab-android-cook-checkpoint.yml` against the previous run logs and the verified toolchain/checkpoint results.
- Confirmed the previous run 51746591091 failure was a wrong editor output directory: the Unreal source checkout is `$RUNNER_TEMP/ue419/Engine`, and its engine binary directory is nested at `$RUNNER_TEMP/ue419/Engine/Engine/Binaries/Linux`.
- Corrected both the editor executable discovery path and the Cook prerequisite path in commit `18e85a881c09eb4923d22f47bb1a97879dea95b8`. This change triggered run 51756316209.
- Static review confirms the current action checks LFS payload presence, verifies the official NDK r12b archive checksum, downloads the official Epic 4.19 release dependency manifest, checks GitDependencies for zero missing paths, verifies the RunUAT tracked blob SHA-256, pins the Clang 5.0 archive SHA-256, installs Android API 26 / Build Tools 26.0.2, restores the two previously validated Android checkpoints, validates required Gradle and native library files, and checks the host editor executable before invoking UAT.
- The action deliberately skips Android target compilation and APK packaging during Cook; it requests Cook/Stage/Pak only, then requires at least one non-empty PAK or OBB greater than 1 MiB and records SHA-256 hashes.
- Known resilience gap found in this review: the workflow currently uploads host-editor diagnostics but does not yet persist the Linux editor executable as its own reusable checkpoint. If Cook fails after the host build, a later runner may need to rebuild the host editor. This should be addressed after the active run completes to avoid triggering a competing full dependency restore while it is running.
- The active run 51756316209 is still in the dependency/toolchain restoration step at the time of this audit. Its later checkpoint, editor, UAT, Cook, and artifact-upload steps have not run yet; therefore those stages cannot be certified as passing or error-free from static inspection alone.
- No additional unverified changes were made to Android build settings, project content, or UAT Cook arguments during this preliminary review. The audit will continue against the live run results before any further workflow edits.


## 132. تدقيق ترابط Workflows وخطة إصلاح مسار Cook/Package (2026-12-25)

### نطاق التدقيق
- أُنشئ فرع عمل معزول `ci/darklab-pipeline-audit` انطلاقاً من commit `118b28d5f887ee8a0f8f44d5cf764972b13c2d03` على فرع `ci/free-runner-preflight`. لا يغيّر ذلك `master` أو `fix/path-a-android-safety` أو PR #1.
- الهدف من الفرع عزل تعديلات التدقيق عن محفزات Push القديمة المرتبطة بالفرع السابق، ومنع تشغيل بناء تلقائي أثناء إعداد الإصلاحات.
- لم يتم تشغيل Workflow أو Build أو Test في هذا الفرع حتى الآن.

### أخطاء/مخاطر مؤكدة من الملفات
1. `.github/workflows/ue419-darklab-android-build.yml`: خطوة Cook/Stage محددة بـ `if: always()`. لذلك قد تعمل حتى إذا فشل بناء Android السابق أو فشل جزء سابق من المهمة. كما أنها تستعمل `-build`، ما يسمح بإعادة بناء الهدف بدلاً من استهلاك مخرجات checkpoint فقط. يجب أن تصبح مرحلة Cook مشروطة بنجاح المراحل السابقة، وأن تكون مستقلة عن إعادة Compile Android.
2. `.github/workflows/ue419-darklab-android-cook-checkpoint.yml`: فحص جاهزية المحرر يستدعي `UE4Editor-Cmd -version` مباشرةً دون حفظ stdout/stderr في ملف مستقل أو جمع `ldd` و`readelf` وبيانات البيئة وإشارة الإنهاء. في run 51756316209 انتهى التنفيذ بالرمز 1 بعد تهيئة SDL والشاشة ومعلومات CPU/الساعة، لكن السجل المتاح لا يحتوي على رسالة Fatal أو stack trace. السبب الجذري ما زال غير مثبت؛ لا يجوز تغيير flags أو المكتبات بالتخمين.
3. ملف Cook الحالي يبني Linux UE4Editor في المهمة نفسها ثم لا يرفع ملف المحرر ومكتباته كـcheckpoint مستقل. فشل Cook لاحقاً أو انتهاء الـrunner يعني فقدان نتيجة بناء المحرر وإعادة بنائه في تشغيل لاحق.
4. `.github/workflows/ue419-darklab-android-package-checkpoint.yml`: يختار أول APK يعثر عليه في كامل workspace باستخدام `find ... -print -quit`. هذا لا يضمن اختيار APK الناتج عن Gradle في التشغيل الحالي إذا احتوى checkpoint على مخرجات أقدم. يجب تحديد المسار الناتج من Gradle والتحقق من حداثته ومحتواه.
5. تحقق ABI في مساري Android يستخدم نمطاً واحداً من `grep -E 'lib/(armeabi-v7a|arm64-v8a)/libUE4.so'`. نجاحه يعني العثور على أحد المسارين على الأقل، ولا يثبت وجود ARMv7 وARM64 معاً. يجب فحص كل ABI منفرداً أو جعل قائمة المكتبات المطلوبة صريحة.
6. `ue419-darklab-android-cook-checkpoint.yml` و`ue419-darklab-android-package-checkpoint.yml` يحتويان على محفز Push عند تعديل ملف Workflow نفسه على فرع `ci/free-runner-preflight`. كما أن `ue419-darklab-linux-build-smoke.yml` و`free-runner-preflight.yml` يعملان على Push عام إلى ذلك الفرع. لذلك كان دفع إصلاحات إلى الفرع القديم قد يطلق عمليات متداخلة وغير مقصودة.
7. معظم Workflows التشخيصية الأخرى تستخدم Push محصوراً بمسار ملف YAML نفسه، ما زال يعني أن تعديل Workflow يطلق تشغيله. يجب إلغاء هذه المحفزات أو حصر التنفيذ في آلية إطلاق متعمدة قبل إجراء تعديلات على الفرع التشغيلي.

### ما تم التحقق منه ولم يظهر كسبب للفشل الحالي
- خطوة استعادة Android compile checkpoint وGradle checkpoint نجحت في run 51756316209.
- التحقق من ملفات Android الأصلية ومكتبات ARMv7/ARM64 وGradle checkpoint اجتاز.
- استعادة مصدر UE 4.19 والاعتماديات المحددة، NDK r12b، SDK API26، Build Tools 26.0.2، JDK8/17 وClang 5.0 اجتازت.
- بناء Linux UE4Editor اكتمل 1,390/1,390 إجراءً في التشغيل 51756316209، ثم فشل اختبار بدء التشغيل؛ لا يوجد دليل أن الفشل من C++ compile/link.
- لا يوجد Cook/Stage ناجح أو PAK/OBB في التشغيل الأخير، ولا يوجد APK لعبة كامل. APK السابق 44MB كان غلاف Android/native فقط ولا يصلح كتسليم قابل للعب.

### تقسيم التنفيذ المستهدف
- Stage 0 — تحقق مسبق من صلاحية checkpoints، SHA-256، تواريخ الصلاحية، بنية الملفات، المساحة، إعدادات المشروع وخرائط Cook؛ يفشل مبكراً قبل تنزيل الاعتماديات إذا كانت المدخلات غير صالحة.
- Stage 1 — استعادة UE4.19 والمكتبات والاعتماديات، وبناء Linux UE4Editor-Cmd مرة واحدة؛ إجراء اختبار تشغيل تشخيصي يحفظ stdout/stderr وexit code و`ldd` و`readelf` وبيئة التشغيل، ثم رفع المحرر ومكتباته كـartifact موثوق مع inventory وSHA-256.
- Stage 2 — استعادة المصدر والاعتماديات وcheckpoint المحرر، تشغيل UAT Cook/Stage/Pak فقط دون إعادة بناء Android، ثم التحقق من PAK/OBB ومحتوى الخرائط وحساب SHA-256 ورفع cooked-content checkpoint.
- Stage 3 — استعادة Android compile checkpoint وGradle checkpoint وcooked-content checkpoint، دمج payload في موضع Android الصحيح، بناء APK دون إعادة Compile، ثم فحص APK بالـaapt وzipalign ومحتويات PAK/OBB ووجود مكتبات ABI المطلوبة.
- Stage 4 — اختبار سلامة التسليم: حجم الملفات، SHA-256، package/version، ABI، ملفات المحتوى، عدم وجود APK shell فارغ، وتقرير نهائي قبل تجربة الهاتف.
- يجب أن تتوقف كل مرحلة تلقائياً عند فشل predecessor أو عدم تطابق artifact metadata/hash. لا تُستخدم `always()` لتنفيذ مرحلة إنتاجية تعتمد على نجاح مرحلة سابقة؛ يقتصر `always()` على حفظ السجلات والتشخيص.

### القيود قبل التشغيل
- لا يزال سبب خروج `UE4Editor-Cmd -version` بالرمز 1 غير معروف من السجل المتاح. أول تعديل تشخيصي يجب أن يجمع الأدلة الكافية لتحديده، لا أن يخفي الفشل أو يتجاوزه.
- لم يتم بعد دمج cooked payload مع Gradle أو إثبات مسار Android النهائي لوضع PAK/OBB داخل APK أو خارجه.
- لم يتم بعد تعديل Workflows أو تشغيل أي مرحلة في هذا الفرع؛ هذه نتائج تدقيق ساكن وخطة إصلاح وليست ادعاءً بنجاح البناء.


## 133. إصلاحات وقائية على فرع التدقيق ومحاولة إطلاق المرحلة (2026-12-25)

### التعديلات المنفذة
- عُزل العمل في `ci/darklab-pipeline-audit`، ولم تُدفع تغييرات إلى `master` أو `fix/path-a-android-safety` أو `ci/free-runner-preflight`.
- عُدّل `.github/workflows/ue419-darklab-android-cook-checkpoint.yml`:
  - أصبح Push trigger مربوطاً بملف تشغيل منفصل `.pipeline/run-cook` على فرع التدقيق، بدلاً من تشغيله عند تعديل YAML نفسه.
  - أضيف جمع `ldd` و`readelf -d` قبل تشغيل المحرر.
  - أضيف فحص صريح للمكتبات الديناميكية المفقودة.
  - أصبحت محاولة `UE4Editor-Cmd -version` تحفظ stdout/stderr في ملف، وتستخدم مهلة زمنية و`strace`، وتطبع آخر المخرجات وآخر استدعاءات النظام عند الفشل.
  - أضيف رفع تشخيصات تشغيل المحرر ضمن artifact.
  - أضيف رفع مبدئي لملفات Linux editor runtime كـcheckpoint إذا اجتاز اختبار التشغيل.
- عُدّل `.github/workflows/ue419-darklab-android-build.yml`:
  - أصبحت خطوة Cook مشروطة بـ`success()` بدلاً من `always()`.
  - أزيل `-build` واستبدل بـ`-skipbuild` حتى لا يعيد Cook بناء هدف Android بعد مرحلة Compile السابقة.
- عُدّل `.github/workflows/ue419-darklab-android-package-checkpoint.yml`:
  - أزيل Push trigger الذي كان يشغّل الحزمة عند تعديل YAML، وأصبحت المرحلة يدوية فقط لحين إثبات تسليم Cook.
  - صُحح checkpoint الافتراضي إلى run `51629940232` الذي يحتوي compile وGradle artifacts الموثقة.
  - أصبح اكتشاف APK محصوراً بمخرجات Gradle الحالية بدلاً من أول APK في كامل workspace.
  - أصبح التحقق يطلب وجود مكتبة UE4 لكل من ARMv7 وARM64 بدلاً من قبول أحدهما فقط.
- حُدّث هذا التقرير في commit `99836c938527ddd0d2df302485474b7444176172`، ثم سُجلت التعديلات اللاحقة في commits الفرع أعلاه.

### محاولة التشغيل ونتيجتها
- أُنشئ marker الملف `.pipeline/run-cook` في commit `80280068037504e212cfca1b3413b8246ea2dc81` بهدف إطلاق مرحلة Cook على فرع التدقيق.
- لم يظهر أي Workflow run مرتبط بالـcommit في GitHub Actions بعد التحقق من قائمة التشغيلات. لذلك لم يبدأ البناء ولم يُستهلك runner.
- أدوات GitHub المتاحة في هذا الاتصال تتيح قراءة التشغيلات والسجلات وإعادة تشغيل jobs فاشلة، لكنها لا تعرض إجراءً لإرسال `workflow_dispatch` أو `repository_dispatch`. كما أن دفع marker عبر أداة GitHub لم ينتج عنه run ظاهر. لم أعد تشغيل job قديم لأنه سيستخدم نسخة Workflow القديمة ولن يختبر التعديلات الجديدة.
- النتيجة: التعديلات محفوظة على فرع التدقيق، لكن لا يوجد تحقق تنفيذي لها حتى الآن. لا يُسجل أي نجاح Cook أو APK جديد.

### أعمال لم تكتمل بعد
- لم يُحسم بعد السبب الجذري لخروج UE4Editor-Cmd بالرمز 1؛ أصبح التشغيل القادم يجمع الأدلة اللازمة بدلاً من إعادة المحاولة العمياء.
- لم يُثبت بعد مكان دمج ملفات PAK/OBB داخل مشروع Gradle/Android؛ لذلك لم أضف نسخاً تخمينياً للملفات إلى `assets` ولم أطلق Package stage على payload غير مثبت.
- يلزم تشغيل Cook المعدّل عبر GitHub Actions ثم فحص artifact والسجلات. بعد نجاحه فقط، يمكن تسجيل run ID في `.pipeline/latest-cook-run.txt` وفتح Package stage.
- لم يُعاد Compile Android؛ نقاط الحفظ الأصلية من run `51629940232` لم تُمس.


## 134. نتيجة تشغيل Cook 51765956545 وتحديد سبب فشل المحرر (2026-12-25)

### نتيجة التشغيل
- Workflow run: `51765956545`
- الرابط: https://github.com/h94687820/DarkLab-port/actions/runs/51765956545
- Job: `160031832381`
- النتيجة: فشل خطوة `Build only the Linux UE4Editor-Cmd host required for cooking`، وتخطيت Cook/Stage ورفع cooked payload.
- استعادة مشروع DarkLab وLFS (395 ملفاً)، اعتماديات UE 4.19 المحددة، NDK r12b، SDK API26، JDK، compile checkpoint وGradle checkpoint نجحت.
- بناء Linux UE4Editor اكتمل حتى مرحلة الربط، وأصبح executable قابلاً للتشغيل. الفشل ليس فشل C++ compile أو dependency acquisition.

### السبب الجذري المؤكد
- سجل المحرر: `Unable to dynamically load libGL. SDL error: "Could not load EGL library": Insufficient drivers or hardware`.
- ثم طلب Unreal الخروج: `FLinuxPlatformMisc::RequestExit(1)`.
- فحص `strace` يؤكد أن العملية وصلت إلى SDL/Display initialization ثم أبلغت عن فشل تحميل EGL/OpenGL، وليس crash أو نقص RAM أو مكتبة shared object عادية.
- artifact التشخيص: `ue419-darklab-cook-checkpoint-diagnostics`, ID `17844181899`, SHA256 `54c99c786a1983c34c0c517d80d028306338f1af826a019a098157a5e8a8f8fc`.
- هذا يثبت أن اختبار `-version` الرسومي كان غير مناسب لبيئة runner headless. لا يوجد دليل أن المحرر نفسه أو كود المشروع معطوب.

### الإصلاح التحضيري
- في commit `7e5a28171a63a6d2db08d92998d40d1af20ccccf` تم تعديل فحص بدء التشغيل لإضافة:
  `-nullrhi -unattended -nop4 -nosplash -stdout -FullStdOutLogOutput`.
- في commit `3c3d82240dbde9134995c79d2f9aa04154de6431` أضيف:
  `-AdditionalCookerOptions=-nullrhi`
  إلى UAT BuildCookRun حتى لا يطلب Cook مسار RHI رسومي على runner بلا GPU/display.
- هذه تعديلات مبنية على رسالة الخطأ المحددة، لكنها غير مثبتة تنفيذياً بعد.

### محاولة إعادة التشغيل
- تم تحديث marker `.pipeline/run-cook` في commit `cf4c9da414c24bd0f4847bf1a6a256bdff0acaf8`.
- لم يظهر run جديد في GitHub Actions أو في قائمة التشغيلات المرتبطة بالـcommit عند الفحص. لذلك لا أزعم أن الإصلاح اجتاز الاختبار، ولم يبدأ Cook جديد بعد هذا التعديل.
- لا تزال checkpoints السابقة محفوظة وصالحة من حيث انتهاء الصلاحية وقت هذا التقرير: compile checkpoint وGradle checkpoint من run `51629940232`؛ لم تتم إعادة Compile Android.


## 135. إعداد النواة الأولية لـ DarkLab Resume Manager وتحليل سرعة الاستعادة (2026-12-25)

### ما تم تحضيره على فرع التدقيق فقط
- أُضيف الملف `Tools/DarkLabResume/resume_manager.py` في commit `7deac83d329f3c97f1592b589c19241d8ca1fc1a`، ثم حُصّن من إعادة تنفيذ الوحدات المكتملة عند تطابق بصمة المدخلات، وأضيف إنشاء manifest بعد إغلاق SQLite WAL، ثم عُدّل ليعتمد على التحقق من ملفات المخرجات في مواضعها مباشرةً بدلاً من نسخها مرة ثانية إلى مخزن كائنات. آخر تعديل مسجل في commit `755d4fd1298922335c0d139d569aa88109c6bb35`.
- أُضيف تصميم التنفيذ والاستعادة في `Documentation/DARKLAB_RESUME_MANAGER_DESIGN.md` في commit `f6071152eb4d5d7cf3cd3fb6a76eee0991e2b9c0`، ثم حُدّث في commit `1f5a66f8414f070bcf1225fe66a4eeb66f0cbb10` ليعكس الاستعادة المباشرة للملفات.
- النواة الحالية تسجل run/task/unit، بصمة المدخلات، الحالة، التقدم، resume token النصي، وبصمات SHA-256 للملفات الناتجة. أمر begin يعيد run أو skip_completed، وأمر restore يتحقق من الملفات التي نزّلها workflow إلى workspace دون نسخها مرة ثانية.
- أمر seal يغلق SQLite WAL ويصدر manifest صغيراً لتسهيل فهرسة الملفات المحفوظة.
- هذه نواة إدارة حالة أولية فقط؛ لم تُربط بعد بـ UBT أو UAT أو Gradle أو تنزيلات HTTP، ولم تُثبت بعد قدرة أي عملية على الاستئناف الداخلي. لا يُسمح بتفسير قيمة 82% على أنها نقطة استئناف حقيقية ما لم توفر الأداة token/state صالحاً أو تُقسّم المهمة إلى وحدات مستقلة.

### تحليل الاستعادة السريعة
- قائمة artifacts من run `51629940232` أظهرت:
  - `darklab-android-compile-checkpoint`: 10,042,208,859 bytes.
  - `darklab-android-gradle-checkpoint`: 2,387,077,773 bytes.
  - `darklab-android-development-apk`: 44,080,508 bytes.
- جرى تنزيل artifact التشخيص الصغير فقط (92,245 bytes)، لا compile checkpoint الكبير. ويظهر سجل Android أن مكتبة ARM64 حجمها 937,769,808 bytes ومكتبة ARMv7 حجمها 914,510,744 bytes.
- لذلك لن يكون الحل السريع هو نسخ كل checkpoint إلى مخزن ثانٍ ثم نسخه مجدداً إلى workspace. التصميم المعدّل يسجل بصمات المخرجات في مواضعها، ويعتمد على تنزيل artifact المرحلة مباشرةً إلى المسارات النهائية ثم التحقق منه في مكانه.
- خطة الفصل: artifacts مستقلة للمحرر المضيف، Android native outputs، Cook payload، وGradle/package؛ لا يُنزّل Gradle خلال Cook ما لم يثبت احتياجه هناك. لم يُعدّل workflow الحالي بعد، ولم تُحذف أي ملفات من checkpoints.
- لا يزال يلزم فحص أحجام ومحتويات Intermediate داخل compile artifact قبل إسقاط أي مجلد أو تقليص checkpoint. لا strip للرموز ولا حذف لمخرجات وسيطة قبل إثبات عدم اعتماد المراحل اللاحقة عليها.

### تدقيق محفزات Workflows
- تمت مراجعة محفزات Workflows الموجودة على `ci/darklab-pipeline-audit`؛ أغلب محفزات Push مقيدة بفرع `ci/free-runner-preflight`، أو `master`، أو مسارات ملفات محددة.
- الـWorkflow الوحيد الذي يستجيب لفرع `ci/darklab-pipeline-audit` هو `ue419-darklab-android-cook-checkpoint.yml`، ومحفزه يتطلب تغيير المسار `.pipeline/run-cook` تحديداً. لم يتم تعديل هذا المسار في هذه المرحلة.
- لذلك أُضيفت ملفات المدير والتوثيق على فرع التدقيق دون إطلاق Workflow. لم يُشغّل أي Action أو Build أو Test، ولم يتغير `master` ولم يُدمج PR #1.

### القيود والخطوة التحضيرية التالية
- GitHub-hosted runners مؤقتة؛ قاعدة SQLite المحلية وحدها لا تحفظ الحالة بين jobs. يجب نشر كل checkpoint إلى artifact shard أو تخزين دائم قبل فقدان runner.
- يجب تصميم آلية نشر incremental لا تعيد رفع كل الملفات مع كل checkpoint، وتحديد حدود عدد artifacts وحجمها ومدة الاحتفاظ قبل اعتمادها.
- يجب إضافة adapter منفصل لكل من UBT وCook وGradle والتنزيل. لا يمكن اعتبار الحفظ المحلي مكافئاً للحفظ البعيد حتى يثبت نشره واستعادته من تشغيل آخر.
- لم تُشغّل اختبارات أو workflows للتحقق من النواة التزاماً ببوابة الموافقة. المطلوب الآن static review إضافي للمدير، ثم تصميم adapter والحفظ البعيد وعرض التغييرات كاملة قبل طلب الموافقة على أي تشغيل.


### تصحيح تسمية واجهة استيراد checkpoint
- بعد المراجعة الساكنة، اتضح أن وظيفة المدير لا تنزّل artifact بنفسها؛ GitHub Actions هو الذي ينزّله إلى workspace، والمدير يتحقق من الملفات في مواضعها دون نسخ ثانٍ. لذلك غُيّر اسم الأمر من `restore` إلى `verify-import` منعاً للإيحاء بأنه ينفذ التنزيل أو النسخ.
- آخر نسخة من المدير في commit `f70ada8ab67b36a6520fc1a089763e0ff51711dc`، وآخر نسخة من وثيقة التصميم في commit `2b2f375d332fca3b869666ef741b8e1b5638cb72`.
- لا توجد أي اختبارات أو Workflows منفذة. لا تزال عملية نشر artifacts واستعادتها بين jobs غير مدمجة، كما أن resume tokens الفعلية لم تُربط بعد بأدوات Unreal أو Gradle.


## 136. تحسينات مدير الاستئناف وتقليل تنزيلات مرحلة Cook (2026-12-25)

### تحسينات نواة Resume Manager
- آخر نسخة من `Tools/DarkLabResume/resume_manager.py` في commit `8ef5beddfb39d5c020852295ab68717e6a45d3c6`.
- إصلاح إنشاء مجلد الحالة قبل فتح SQLite؛ كانت النسخة السابقة ستفشل عند أول تشغيل إذا لم يكن مجلد الحالة موجوداً.
- إضافة ترحيل آمن لقاعدة البيانات لإضافة `verified_at` دون إسقاط السجلات الموجودة.
- إضافة فحص metadata للملفات (الحجم وmtime وctime وinode) بعد التحقق الكامل من SHA-256. عند استيراد artifact يتم حساب SHA-256 مرة واحدة وتسجيل metadata؛ عند إعادة فحص وحدة مكتملة يمكن تجنب قراءة الملفات الكبيرة مرة أخرى ما دامت metadata لم تتغير. إذا تغيرت metadata يعاد التحقق الكامل من SHA-256 قبل تخطي الوحدة.
- إضافة أمر `unit` لاسترجاع حالة الوحدة وresume_state المخزن، مع بقاء مسؤولية تمرير token الحقيقي إلى أداة التنفيذ على adapter الخاص بها. كما أُضيف التحقق من المخرجات قبل sealing للـmanifest، مع رفض الوحدات المكتملة بلا ملفات ناتجة.
- منع تسجيل وحدة مكتملة بلا مخرجات، وإضافة تحقق صريح من وجود المخرجات وسلامتها.
- هذه التغييرات لم تُختبر تنفيذياً؛ لم يتم تشغيل Python tests أو workflows.

### تقليل نقل البيانات إلى Cook
- في commit `b72d8a6561a2584a9b5e51f9afcb37a1d4dd49ed` تم حذف تنزيل artifact `darklab-android-gradle-checkpoint` من Workflow `ue419-darklab-android-cook-checkpoint.yml`.
- أزيلت أيضاً فحوص Gradle المرتبطة به من Cook stage، وصُحح وصف input ليشير إلى Android compile checkpoint فقط.
- الأثر المتوقع: تفادي تنزيل نحو 2.39 GB غير مستخدمة في مرحلة Cook، دون تغيير compile checkpoint أو ملفات Android الناتجة.
- تأكد بالفحص الساكن أن trigger ما زال مقيداً بملف `.pipeline/run-cook` على فرع `ci/darklab-pipeline-audit`، وأن تعديل YAML وحده لا يطلق Cook workflow.
- لم يتم تشغيل Workflow للتحقق من التعديل.

### حدود Iterative Cook
- مصدر Epic الرسمي لإصدار UE 4.17 يذكر أن Iterative Cooking يستخدم Asset Registry؛ وهذا يدعم استخدامه كآلية لتقليل إعادة الطبخ بين التشغيلات إذا استُعيدت بيانات Cook الصحيحة.
- لم نضف `-iterate` إلى الأمر الحالي بعد؛ لأن Workflow لا يستعيد حالياً Cook checkpoint سابقاً، ولأننا لم ننشئ بعد manifest يربط مخرجات Cook ببصمة ملفات المشروع وإعدادات الطبخ. إضافة الخيار وحده دون استعادة بيانات Cook السابقة لا تحقق استئنافاً مفيداً، وقد تعطي انطباعاً زائفاً بأن الحفظ الداخلي اكتمل.
- يلزم قبل تفعيله: تصميم input اختياري لمعرف Cook run سابق، تنزيل Cook artifact فقط عند تحديده، التحقق من commit وبصمة إعدادات المشروع، ثم تشغيل iterative cook مع الاحتفاظ بمخرجات Saved/Cooked السابقة. يجب إثبات ذلك في مراجعة ساكنة قبل أي تنفيذ.

### الحالة الحالية
- تم تحديث وثيقة التصميم `Documentation/DARKLAB_RESUME_MANAGER_DESIGN.md` في commit `fccf50a77543ecd5bc318c0f744a0a6f85f84a75`.
- لا يوجد Workflow أو Action أو Build أو Test تم تشغيله خلال هذه المرحلة.
- لا يزال المدير غير مربوط بواجهات UBT/UAT/Gradle، ولا تزال آلية نقل قاعدة الحالة والـmanifest ومخرجات الوحدات كـartifacts منفصلة غير مطبقة.
- لا تزال ملفات `master` وPR #1 دون تغيير.


## 137. إزالة تنزيل Compile checkpoint غير المستخدم من Package stage (2026-12-25)

### التدقيق
- تمت مراجعة كامل Workflow `ue419-darklab-android-package-checkpoint.yml`.
- Package stage ينفذ `./gradlew :app:assembleDebug` داخل `Intermediate/Android/APK/gradle`، ويتحقق من وجود مكتبات `.so` داخل مجلد Gradle نفسه.
- لا توجد أي إشارة لاحقة إلى `Binaries/Android` أو `Intermediate/Build/Android` أو ملفات أخرى من artifact `darklab-android-compile-checkpoint`.
- سجل البناء السابق يؤكد أن ملفات `.so` نُسخت بالفعل إلى مشروع Gradle أثناء إنشاء checkpoint؛ كما أن فحص Package workflow يطلب وجود هذه الملفات داخل Gradle checkpoint.

### التعديل
- في commit `2fbe8b0c68b3f2f8a26f0594cc9bba4dc05cc661` حُذف تنزيل `darklab-android-compile-checkpoint` من Package workflow.
- صُحح وصف input ليطلب run ID يحتوي Gradle checkpoint فقط.
- تم التحقق ساكناً من بقاء Workflow يدوياً فقط، ومن استمرار تنزيل Gradle checkpoint وفحص مكتباته، وعدم وجود مرجع إلى compile artifact.

### أثر النقل المتوقع
- Package stage يتجنب تنزيل نحو 10.04 GB غير مستخدمة.
- Cook stage يتجنب تنزيل نحو 2.39 GB من Gradle checkpoint.
- التوفير المقصود هنا هو تجنب نقل artifacts غير لازمة، لا حذف الملفات من المصدر أو من checkpoints المحفوظة.
- لا يزال Package stage لا يدمج Cook payload؛ ولذلك لا ينتج هذا التعديل وحده APK لعبة قابل للعب. يجب ربط Cook payload بالـGradle package لاحقاً والتحقق من وجود ملفات اللعبة فعلياً داخل APK/OBB.

### الحالة
- وثيقة التصميم حُدّثت في commit `4d86eb51eb3c986495972c5c05185f5d213a26f5`.
- لم يتم تشغيل Package أو Cook workflow أو أي اختبار.
- لا يزال `master` وPR #1 دون تغيير.


### مراجعة إضافية لسلامة مدير الاستئناف
- آخر نسخة من المدير أصبحت commit `793b049dce70163f6975c5e906780fc8b1c4a55d`.
- أُضيف رفض انتقال وحدة إلى failed ما لم تكن running فعلاً، ورفض sealing لاسم run غير مسجل، والتحقق من عدم وجود وحدتين تسجلان نفس مسار المخرج ببصمات مختلفة داخل manifest.
- لم يتم تنفيذ أي اختبار للتحقق من هذه الحالات؛ التغييرات مراجعة ساكنة فقط.

## 138. Cook checkpoint audit — 2026-12-25

This was a read-only audit. No workflow, action, build, or test was started.

### Current Cook workflow behavior

The current workflow `.github/workflows/ue419-darklab-android-cook-checkpoint.yml` (blob `0ea54c79bf735a7ef0ed5467057ca808997b534d`) has these relevant properties:

- The project is checked out from the fixed ref `fix/path-a-android-safety`; the exact checked-out commit is not currently written into a Cook manifest.
- The Engine is cloned from `4.19.0-release`; the resolved Engine commit is printed in the log but is not recorded in a machine-verifiable checkpoint manifest.
- The only restored artifact is `darklab-android-compile-checkpoint`.
- The UAT invocation runs `BuildCookRun -cook -stage -pak -skipbuild -skippackage` with `-AdditionalCookerOptions=-nullrhi`.
- No prior Cook artifact is downloaded and no `-iterate` option is passed.
- The upload step is guarded by the existence of `Saved/StagedBuilds/**`, but it uploads both `Saved/StagedBuilds/` and `Saved/Cooked/` with `if: always()`. Therefore, mere presence of staged files is not a sufficient proof that the Cook completed successfully or that the checkpoint is reusable.
- The upload currently has no manifest binding the cooked output to the project commit, Engine commit, Android target/configuration, UAT arguments, or relevant project settings.

### Verified state of previous Cook attempts

Read-only artifact listings showed:

- Run `51765956545` has only `ue419-darklab-cook-checkpoint-diagnostics`; it has no `darklab-android-cooked-content-checkpoint` artifact.
- Run `51756316209` likewise has only the diagnostics artifact; it has no Cook content checkpoint.
- The known successful Android compile/Gradle run `51629940232` contains compile and Gradle checkpoints, but no Cook content checkpoint.

Consequently, there is currently **no verified previous Cook artifact to restore**. The next Cook attempt cannot legitimately claim to resume from a prior Cook result. It must be treated as a first Cook unless a separately verified Cook artifact is later found.

### Project inputs that must be bound into a Cook manifest

The current Path A branch head is `b16dcb8c8fdb6f123a6c84e70f527342d366b215`. The checked project settings currently include:

- `DarkLab.uproject`: EngineAssociation `4.19`.
- `Config/DefaultGame.ini`: `bCookAll=False`, `bCookMapsOnly=False`, and maps `/Game/Maps/TestMap` and `/Game/Maps/MenuMap`.
- `Config/DefaultEngine.ini`: Android package `com.darklab.port`, Min SDK 21, Target SDK 26, SDK API 26, NDK API 21, ARMv7 and ARM64 enabled, ES3.1 enabled, ES2/Vulkan disabled, and `bPackageDataInsideApk=True`.

The manifest should also record the actual resolved Engine Git commit (not only the tag), UAT command/arguments, target platform, client configuration, relevant environment/toolchain identifiers, schema version, source/config fingerprints, originating run ID, completion status, and a per-file output inventory with SHA-256 and sizes.

### Required safety and validity changes before enabling Cook reuse

1. A candidate prior Cook artifact must be explicitly selected by a new optional input; blank means no prior Cook restore.
2. Restore into the same relative project paths, then validate the manifest before enabling iterative reuse.
3. Reject reuse unless the project commit, Engine commit, platform/configuration, UAT arguments, and relevant input fingerprints match the manifest's declared compatibility policy.
4. Publish a reusable Cook checkpoint only after the UAT process exits successfully and the required staged payload is present and validated. A failed or interrupted Cook may publish diagnostics, but must not be labelled a reusable completed Cook checkpoint.
5. Keep diagnostics and reusable payload artifacts separate. A diagnostic artifact must never be mistaken for a Cook checkpoint.
6. Only consider `-iterate` after the exact UE 4.19 source implementation and required persisted Cook metadata have been verified. Iterative Cook can reduce repeated work; it is not evidence of arbitrary mid-asset continuation or an 82% resume guarantee.
7. Do not split the two configured maps into independent Cook jobs until their asset dependencies and UAT map-selection behavior have been proven. A naive map split could omit shared dependencies or produce incomplete staged content.

### Current conclusion

The Cook checkpoint path is not yet resumable: no previous Cook payload artifact exists, and the current workflow has no restore/manifest/compatibility gate. The safe next preparation step is to design and review the manifest and artifact lifecycle first. No workflow changes or execution are authorized by this audit.


## 139. First recovery-engine integration with Resume Manager — 2026-12-25

### Changes on `ci/darklab-pipeline-audit`

- Added `Tools/DarkLabResume/recovery_engine.py`.
- The recovery orchestrator uses the existing `ResumeStore` and its SQLite database; it does not create a separate progress database.
- Before running a unit it calls `begin`. A verified completed unit is skipped without launching its command.
- Failed command output is retained in per-attempt logs. The analyzer records a classification, cause, confidence, evidence, exit code, log path, and log SHA-256 in `recovery_events`.
- The first automatic repair policy is deliberately conservative: bounded exponential retry for recognized transient network/service errors only. Unknown, compiler, permission, missing-input, and disk-full errors are recorded and returned for review; no speculative file edits or destructive cleanup are performed.
- Successful commands must declare outputs; those outputs are verified and sealed through the existing ResumeStore checkpoint mechanism.
- Retry idempotency keys include the retry ordinal so bounded retries of the same transient signature are possible without unbounded duplicate attempts.
- Updated `resume_manager.py` so `fail` can transition only active units. A late error cannot overwrite a completed checkpoint.
- Added isolated tests in `Tools/DarkLabResume/test_recovery_engine.py` for transient retry and checkpoint, completed-unit skipping, unknown errors, and completed-state protection.
- Updated `Documentation/DARKLAB_RESUME_MANAGER_DESIGN.md` with the new integration boundary and current limitations.

### Important limitations

- These files are integrated at the Python API/SQLite level, but Cook and Package GitHub Actions have not yet been wired to call the recovery runner.
- The automatic repair catalog currently retries known transient network/service errors; it does not yet repair C++ source errors or modify toolchain/configuration files.
- No exact UE 4.19 per-asset Cook resume capability has been established. A UAT adapter and safe Cook unit boundaries remain prerequisites.
- The added tests have not been executed. No syntax check, unit test, workflow, build, or action was run in this change.
- Existing checkpoints and artifacts were not modified. `.pipeline/run-cook`, all workflow YAML files, `master`, and PR #1 were not changed.

### Next integration stage

Statically review the new runner and tests, then design stage-specific adapters and manifests. Only after that review should the Cook/Compile/Package workflows be modified. Workflow execution remains separate from this source integration.


### Source-level review checkpoint

- Recovery engine latest commit at this review point: `d83d9e47a600b3b40a5b4068bcfd3478d94fb8bb`.
- Resume manager latest content blob: `0e52a517a872af5aeb1976760ed9b57306acfd9d`.
- Test file content blob: `a13f06c2ec985713875fd1bf99a06b8b7b6c6ba4`.
- A repository comparison against the pre-integration branch head shows changes limited to the recovery engine, resume manager, its isolated test file, and the two recovery documentation files. No workflow YAML, trigger file, existing checkpoint, or artifact was changed.
- The compiler-log signature was corrected to recognize common `file:line:column: error:` diagnostics. This remains classification only; it does not imply automatic source repair.


## 140. Manual recovery fallback and isolated test workflow — 2026-12-25

### Implementation
- Added `Tools/DarkLabResume/manual_fallback.py`, a durable manual-repair state machine stored in the same SQLite database as Resume Manager.
- Connected recovery exhaustion in `recovery_engine.py` to the gate. Unsupported/unrecoverable failures now return `manual_repair_required` and the message `Please repair manually`.
- While a unit is awaiting manual repair, the orchestrator refuses to launch it again.
- A repair revision must differ from the failed revision. This does not prove the repair is correct; the failed unit must run successfully and its outputs must be checkpointed.
- Changed input fingerprints are rejected for completed units. A failed unit may be retried with a new fingerprint after the manual repair has been submitted.
- The gate moves to `RESUMED` only after the failed unit is complete in Resume Manager.
- Added isolated integration coverage for an unrecoverable unit, the manual gate, blocked reruns before repair submission, changed-input retry after repair, and successful gate release.

### Test workflow
- Added `.github/workflows/darklab-recovery-isolated-tests.yml`.
- Trigger is `workflow_dispatch` only. It does not use push or path triggers.
- It checks out the audit branch, runs Python unit tests in temporary directories, and uploads a small test report.
- It does not invoke Unreal Engine, UBT, UAT/Cook, Gradle, or the production Android workflows.

### Documentation
- Added `Documentation/DARKLAB_AUTOMATED_RECOVERY_GUIDE.md` with implementation architecture, state transitions, code responsibilities, CLI examples, security constraints, testing instructions, and the production integration boundary.
- Updated `Documentation/DARKLAB_RESUME_MANAGER_DESIGN.md`.

### Verification status and remaining work
- Source changes and workflow YAML were committed to `ci/darklab-pipeline-audit`.
- The isolated workflow has not yet been dispatched; no test pass is claimed.
- The manual gate currently provides the durable state transition and blocks/resumes the same unit through the Python orchestrator. It is not yet wired to the existing Cook/Package production workflows.
- Cross-run upload/download of the SQLite state bundle and exact checkpoint artifacts, UBT/UAT/Gradle adapters, and automatic detection/triggering after a manual repair commit remain future integration tasks.
- GitHub Actions cannot wait indefinitely. The production workflow must stop after publishing a durable recovery bundle and a continuation run must restore it. The Actions run must not be marked successful while the overall build remains incomplete.
- No production build, Cook, Package workflow, master branch, PR #1, or existing checkpoint artifact was changed or executed.


## 141. Cross-workflow recovery checkpoint test harness — 2026-12-25

### Added
- `Tools/DarkLabResume/checkpoint_e2e.py`: two-phase synthetic scenario. Prepare creates six verified units and fails unit 7 into manual fallback. Continue restores the persisted SQLite database and outputs, verifies them, submits a repair revision, skips units 1-6, reruns unit 7, then completes units 8-10 and seals a final manifest.
- `.github/workflows/darklab-recovery-checkpoint-prepare.yml`: manual-only prepare workflow; uploads state, outputs, manifest and logs as `darklab-recovery-checkpoint`.
- `.github/workflows/darklab-recovery-checkpoint-continue.yml`: manual-only continuation workflow; requires the source run ID and repair revision, restores the exact prior run artifact and verifies continuation.
- Updated `.github/workflows/darklab-recovery-isolated-tests.yml` to compile the recovery modules and run both synthetic phases in temporary storage.

### Expected proof
The continuation deliberately invokes units 1-6 with commands that exit 99 if executed. A passing result therefore proves those units were skipped from imported verified checkpoints. Unit 7 must execute successfully after repair, and units 8-10 must then complete. Final verification requires ten complete units and ten verified output files.

### Current execution status
The workflows and scripts are committed but have not been dispatched. No Actions run result or passing test is claimed. The GitHub connector available for this session supports reading workflow runs and artifacts, but does not expose a workflow-dispatch action. The workflow files are manual-only and can be launched from the Actions UI.

### Production workflow status
The existing six-hour UE4.19 Cook workflow and Android package workflow remain unchanged. The new two-run checkpoint scenario is a synthetic proof harness, not yet a production Cook adapter. Production wiring still requires careful source-run/commit/toolchain fingerprints, artifact provenance verification, UAT wrapper integration, and proof of safe Cook output reuse. No Cook, UBT, Gradle, or Android build was run.


### Automatic manual-repair detection in the synthetic harness
- The continuation workflow supports a push trigger on `.pipeline/manual-recovery-run` in `ci/darklab-pipeline-audit`.
- The marker file contains the numeric source prepare-run ID. The workflow downloads the named checkpoint artifact from that exact run.
- The continuation script checks the artifact's embedded `e2e-<run_id>` against the selected source run ID before using it.
- The pushed commit SHA is passed as the repair revision. The manual continuation path remains available through `workflow_dispatch`.
- This auto-trigger is deliberately scoped to the synthetic E2E harness and is not yet connected to the production Cook/Package workflows.


## 142. Recovery-aware full Android APK workflow authored — 2026-12-25

### Added
- `.github/workflows/ue419-darklab-android-apk-recovery.yml`
- `Tools/DarkLabResume/ue419_stage_runner.py`

### Workflow behavior
- Manual `workflow_dispatch` only; no push, schedule, or automatic production trigger.
- Before acquiring the large UE toolchain, it runs Python syntax compilation, the recovery unit suite, and the complete synthetic auto-repair E2E scenario.
- Checks out the current `ci/darklab-pipeline-audit` branch with Git LFS assets.
- Restores the historical UE 4.19 toolchain used by the existing build path: UE `4.19.0-release`, verified NDK r12b, Android SDK API 26 / Build Tools 26.0.2, JDK 8 for legacy packaging, Gradle 3.5, and the pinned host Clang 5.0.0 archive.
- Compiles the Android target through the recovery-aware stage runner.
- Builds and probes the Linux `UE4Editor-Cmd` host needed by UAT.
- Runs one complete UAT `BuildCookRun` operation with Cook, Stage, Pak, and Package enabled. Unlike the existing checkpoint Cook workflow, this candidate does not pass `-skippackage`.
- Locates and validates the resulting Development APK: package ID `com.darklab.port`, ZIP alignment, ARMv7 and ARM64 `libUE4.so`, and at least 1 MiB of cooked `.pak`/`.obb` data embedded inside the APK (the project is configured for data-inside-APK packaging).
- Uploads `darklab-android-development-apk` only after all checks pass.

### Recovery integration
- The compile stage and the combined UAT Cook+Package stage use the existing `ResumeStore`, `RecoveryOrchestrator`, and `ManualRecoveryGate`.
- Each successful stage writes a SHA-256 output manifest. Restored manifests are checked against the actual output files before a completed stage can be skipped.
- The logical recovery run key and SQLite state are preserved in `darklab-android-production-recovery-state`; native binaries, the generated Gradle project, and completed staged payload are split into separate artifacts to avoid one oversized bundle.
- To continue after a repair, dispatch the same workflow and provide the previous run ID in `resume_run_id`. The workflow restores the recovery-state, native-binary, Gradle-project, and staged-payload artifacts; a completed compile stage can be skipped when its input fingerprint and output hashes still match.
- The UAT Cook+Package operation is deliberately one opaque recovery unit. If it fails, that entire UAT operation is rerun after a new revision; this is not per-asset or mid-Cook resume.
- Recognized transient network/service errors receive bounded retries. Unsupported compiler, UAT, permission, missing-input, or other failures enter the manual-repair gate. No general Unreal/C++ auto-fixer is claimed.
- The Linux UE4Editor-Cmd host is rebuilt/probed on each continuation; it is not yet a reusable cross-run checkpoint.

### Static review and boundaries
- Existing `ue419-darklab-android-build.yml`, `ue419-darklab-android-cook-checkpoint.yml`, and `ue419-darklab-android-package-checkpoint.yml` were not modified.
- `.pipeline/run-cook`, `main`, and PR #1 were not modified.
- This is a new production candidate workflow. It has not been dispatched. No UBT, UAT, Cook, Gradle, Android build, or APK validation has been executed by this change.
- The workflow requires the existing `UE_SOURCE_TOKEN` repository secret to access Epic's private Unreal Engine source.
- The recovery bundle includes large native/cooked outputs and may consume substantial Actions artifact storage.
- A successful workflow run and real-device installation/gameplay test are still required before declaring the APK production-ready.


## 143. Android GitDependencies selection correction — 2026-12-25

The first production APK attempt (run `51796459433`) reached the final Android link stage but failed because the UE 4.19 dependency downloader reported:

`Checking dependencies (excluding Win32, Win64, Mac, Android)...`

The workflow had downloaded host dependencies while explicitly leaving Android dependencies excluded. The later zero-missing dry-run therefore did not prove Android prerequisites were present. The link step exposed absent Android libraries including `libbsdsignal.a`, PhysX PROFILE libraries, ICU, FreeType, HarfBuzz, PNG, curl, Vorbis, Opus and Speex.

Correction committed in `460e0d2e36ca787c9eb416e6d54f2b8ed5894a7f`:
- Pass `--include=Android` to both GitDependencies acquisition and dry-run verification.
- Fail the dependency stage if the post-check still reports Android in its excluded set.
- Require the previously missing ARMv7 bsdsignal archive to exist before starting UBT.

This is a workflow dependency-selection fix, not a claim that the Android build now passes. The corrected workflow has not been run. The next run must verify that the Android dependency selection is active and that the expected libraries are present before paying the cost of the full compile.
