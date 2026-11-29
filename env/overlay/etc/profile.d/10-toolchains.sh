# 10-toolchains.sh -- environment for the bundled toolchains layer
# (Android SDK tools, JDK 21, Node.js, REA, JADX, Apktool). Sourced by every
# shell after 00-env.sh, and by agy-rea-mcp.

if [ -d "$PREFIX/lib/jvm/java-21-openjdk" ]; then
    export JAVA_HOME="$PREFIX/lib/jvm/java-21-openjdk"
fi
if [ -d "$PREFIX/opt/android-sdk" ]; then
    export ANDROID_HOME="$PREFIX/opt/android-sdk"
    export ANDROID_SDK_ROOT="$ANDROID_HOME"
fi

# REA (Reverse Engineer Anything) integrations
[ -x "$PREFIX/bin/adb" ] && export REA_ADB_PATH="$PREFIX/bin/adb"
[ -x "$PREFIX/bin/apktool" ] && export REA_APKTOOL_COMMAND="$PREFIX/bin/apktool"
for _agy_jar in "$PREFIX"/share/rea/jadx-headless-mcp-*-all.jar; do
    [ -f "$_agy_jar" ] && export REA_JADX_MCP_JAR="$_agy_jar"
done
unset _agy_jar
