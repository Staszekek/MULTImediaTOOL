# Narzędzia do zbudowania aplikacji na Androida bez Android Studio (jak użyć: README.md obok).
# Pobierając je, akceptujesz licencję Android SDK: https://developer.android.com/studio/terms
FROM eclipse-temurin:21-jdk-noble AS build
RUN apt-get update && apt-get install -y --no-install-recommends python3-pip unzip && rm -rf /var/lib/apt/lists/*
ENV ANDROID_HOME=/opt/android
ENV PATH=/opt/gradle/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH
# get <adres> <suma kontrolna> <folder docelowy>: pobiera, sprawdza i rozpakowuje bez zewnętrznego folderu z ZIP-a
RUN printf '%s\n' '#!/bin/sh' 'set -e' 't=$(mktemp -d)' 'curl -fsSL -o $t/a.zip "$1"' \
      'case ${#2} in 40) s=sha1sum;; *) s=sha256sum;; esac' 'echo "$2  $t/a.zip" | $s -c -' \
      'mkdir -p "$3" $t/z' 'unzip -q $t/a.zip -d $t/z' 'cp -a $t/z/*/. "$3"' 'rm -rf $t' > /usr/local/bin/get \
    && chmod +x /usr/local/bin/get
ARG SDK=https://dl.google.com/android/repository
RUN get https://services.gradle.org/distributions/gradle-8.14.3-bin.zip bd71102213493060956ec229d946beee57158dbd89d0e62b91bca0fa2c5f3531 /opt/gradle
RUN get $SDK/platform-34-ext7_r03.zip 1f2e9478d6a7601425ceaa553311dc43191f103d $ANDROID_HOME/platforms/android-34 \
 && get $SDK/build-tools_r35_linux.zip 2cfaa0bbb2336e9ec18ed3ecea84fa2e2af607bc $ANDROID_HOME/build-tools/35.0.0 \
 && get $SDK/platform-tools_r37.0.3-linux.zip e1579b288a7ae4e9bc28dedec6a154d78b3c04ed $ANDROID_HOME/platform-tools

# Wirtualny telefon do sprawdzenia aplikacji (potrzebuje /dev/kvm)
FROM build AS phone
RUN apt-get update && apt-get install -y --no-install-recommends libpulse0 libnss3 libx11-6 libx11-xcb1 libxcb-cursor0 \
      libxcomposite1 libxcursor1 libxi6 libxtst6 libxkbfile1 libxkbcommon-x11-0 libasound2t64 libgl1 libglu1-mesa \
    && rm -rf /var/lib/apt/lists/*
RUN get $SDK/emulator-linux_x64-16970787.zip 5f7314368fc6c05c937f6991bb4106214dc389e7 $ANDROID_HOME/emulator
RUN get $SDK/sys-img/android/x86_64-34_r04.zip 5f6a249f9bc3b1b4c459b13ce2eb646c9680bed1 $ANDROID_HOME/system-images/android-34/default/x86_64
RUN mkdir -p /root/.android/avd/telefon.avd \
 && printf '%s\n' 'avd.ini.encoding=UTF-8' 'path=/root/.android/avd/telefon.avd' 'target=android-34' > /root/.android/avd/telefon.ini \
 && printf '%s\n' 'avd.ini.encoding=UTF-8' 'AvdId=telefon' 'abi.type=x86_64' 'hw.cpu.arch=x86_64' 'hw.cpu.ncore=4' 'hw.ramSize=4096' \
      'hw.lcd.width=1080' 'hw.lcd.height=2340' 'hw.lcd.density=420' 'hw.keyboard=yes' 'hw.gpu.enabled=yes' \
      'disk.dataPartition.size=6G' 'image.sysdir.1=system-images/android-34/default/x86_64/' 'tag.id=default' \
      > /root/.android/avd/telefon.avd/config.ini
CMD ["emulator", "-avd", "telefon", "-no-window", "-no-audio", "-no-boot-anim", "-no-snapshot", "-gpu", "swiftshader_indirect"]
