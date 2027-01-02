.PHONY: all android ios test core check
all: check test core android ios

android:
	cd android && ./gradlew testDebugUnitTest assembleDebug

ios:
	xcodebuild build -project LaserNotes.xcodeproj -scheme LaserNotes \
	  -destination 'generic/platform=iOS' -derivedDataPath build/ios \
	  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY=""

test:
	python3 -m unittest discover -s tests -v
	node --input-type=module --check < web/app.js
	node --input-type=module --check < web/users.js
	node --input-type=module --check < web/pair.js
	node --test tests/save.test.mjs

check:
	python3 tools/genproj.py
	git diff --exit-code -- LaserNotes.xcodeproj
	python3 tools/mobile.py --check

core:
	mkdir -p build
	swiftc $(SWIFTFLAGS) Shared/Notebook.swift Shared/Markdown.swift Shared/Rules.swift LaserNotes/Sync.swift mobile/Tests.swift -o build/mobile-tests
	./build/mobile-tests
