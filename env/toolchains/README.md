# Bundled toolchains layer

Tools that ship inside the APK so every chat and project can use them without
downloading anything:

| Purpose | Tools |
| --- | --- |
| Android app development | JDK 21 (`java`, `javac`, `keytool`…), `kotlinc`, `aapt2`, `aapt`, `zipalign`, `d8`, `apksigner`, `adb`, `fastboot`, SDK layout in `$PREFIX/opt/android-sdk` (`platforms/android-33`, `build-tools/<ver>`, `platform-tools`) |
| Reverse engineering | REA (`rea-agents`, MCP server `rea` + `rea` CLI), JADX, Apktool, Node.js 24 LTS, `jadx-headless-mcp` (REA's APK backend) |

## How it is built (CI)

`.github/workflows/build-and-release.yml` → step *Build Bundled Toolchains Layer*:

1. `npm install -g --prefix … rea-agents@<ver> --os=android --cpu=arm64 --ignore-scripts`
   (REA ships bundled pure-JS dependencies), then prunes binaries that cannot load on
   Android: node-pty's macOS/Windows/glibc prebuilds, REA's Windows native module and
   `frida`. REA's MCP server starts without them; only live process capture is lost.
2. Downloads `jadx-headless-mcp-0.8.0-all.jar` and verifies the SHA-256 published in REA's docs.
3. `env/scripts/build_toolchains.py` resolves `packages.txt` against the Termux
   aarch64 index (skipping packages already in the base bootstrap), verifies every
   `.deb` against the index SHA-256, unpacks them into a staging prefix, recreates
   `update-alternatives` links from each `postinst` (e.g. `bin/java`), adds the SDK
   layout and REA, registers everything in the env `pkg` database and writes
   `toolchains/dist/toolchains.tar.gz` + `toolchains.sha256`.
4. `env/build.sh assets` stages the layer to `assets/env/toolchains/`.

The base `bootstrap.tar.gz` is not changed.

## How it is installed (device)

`ToolchainInstaller` (called by `EnvInstaller`) extracts the tarball into `$PREFIX`
on a fresh install and whenever the bundled checksum differs from
`$PREFIX/var/lib/agy/toolchains.sha256` (app updates). Files listed by the previous
version in `var/lib/agy/toolchains.files` are removed first; other files (user
packages, edits) are untouched. The usual prefix/shebang/symlink rewriters then run.

`ToolchainRegistration` (after the env is ready) keeps the *Bundled Toolchains*
block of `~/.gemini/config/AGENTS.md` in sync with the seed copy and registers the
`rea` MCP server (`$PREFIX/bin/agy-rea-mcp`) in `~/.gemini/config/mcp_config.json`
without touching other servers. `etc/profile.d/10-toolchains.sh` exports
`JAVA_HOME`, `ANDROID_HOME`, `REA_ADB_PATH`, `REA_APKTOOL_COMMAND` and
`REA_JADX_MCP_JAR`. Run `agy-toolchains` on the device to list versions and check
that each tool starts.

## Changing the contents

Edit `packages.txt` (Termux package names) or the REA version in the workflow.
Not bundled on purpose: Gradle (Android Gradle Plugin builds still need Maven
network access) and newer Android platform jars (the Android SDK license does not
allow redistributing them; the layer reuses the repo's `tools/android.jar`, API 33).
