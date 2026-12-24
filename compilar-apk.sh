#!/usr/bin/env bash
set -euo pipefail
export JAVA_HOME="$HOME/workspace/android-build/jdk"
export PATH="$JAVA_HOME/bin:$PATH"
SDK="$HOME/workspace/android-build/sdk"
BT="$SDK/build-tools/34.0.0"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
KOTLINC="$HOME/workspace/android-build/kotlinc/bin/kotlinc"
STDLIB="$HOME/workspace/android-build/kotlinc/lib/kotlin-stdlib.jar"
KEYSTORE="$HOME/workspace/android-build/debug.keystore"
BASE="$HOME/workspace/proactivity/amor-21/web"
PROJ="$BASE/apk-projeto"
BUILD="$BASE/build"
rm -rf "$BUILD"
mkdir -p "$BUILD/res-compilados" "$BUILD/gen" "$BUILD/classes" "$BUILD/dex"
"$BT/aapt2" compile --dir "$PROJ/app/src/main/res" -o "$BUILD/res-compilados/res.zip"
"$BT/aapt2" link -o "$BUILD/sem-dex.apk" -I "$ANDROID_JAR" \
  --manifest "$PROJ/app/src/main/AndroidManifest.xml" \
  -A "$PROJ/app/src/main/assets" \
  --java "$BUILD/gen" \
  --min-sdk-version 26 --target-sdk-version 34 \
  --version-code 3 --version-name 3.0-web \
  "$BUILD/res-compilados/res.zip"
find "$BUILD/gen" -name "*.java" > "$BUILD/fontes-java.txt"
javac -cp "$ANDROID_JAR" -d "$BUILD/classes" @"$BUILD/fontes-java.txt"
find "$PROJ/app/src/main/java" -name "*.kt" > "$BUILD/fontes-kt.txt"
"$KOTLINC" @"$BUILD/fontes-kt.txt" -cp "$ANDROID_JAR:$BUILD/classes" \
  -d "$BUILD/classes" -jvm-target 17 -nowarn
find "$BUILD/classes" -name "*.class" > "$BUILD/classes.txt"
"$BT/d8" --lib "$ANDROID_JAR" --min-api 26 --output "$BUILD/dex" \
  @"$BUILD/classes.txt" "$STDLIB"
cp "$BUILD/sem-dex.apk" "$BUILD/com-dex.apk"
(cd "$BUILD/dex" && zip -q "$BUILD/com-dex.apk" classes.dex)
"$BT/zipalign" -f 4 "$BUILD/com-dex.apk" "$BUILD/alinhado.apk"
"$BT/apksigner" sign --ks "$KEYSTORE" --ks-pass pass:android --key-pass pass:android \
  --ks-key-alias androiddebugkey \
  --out "$BASE/amor-21-web.apk" "$BUILD/alinhado.apk"
"$BT/apksigner" verify --print-certs "$BASE/amor-21-web.apk" | sed -n "1,3p"
"$BT/aapt2" dump badging "$BASE/amor-21-web.apk" | sed -n "1,10p"
unzip -l "$BASE/amor-21-web.apk" | grep -E "assets|classes.dex"
ls -lh "$BASE/amor-21-web.apk"
sha256sum "$BASE/amor-21-web.apk"
