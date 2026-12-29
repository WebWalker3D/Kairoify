# Copyright (c) 2026 WebWalker3D. Licensed under CPAL-1.0; see LICENSE.
PREFIX ?= $(HOME)/.local
APP := $(PREFIX)/lib/kairoify
OUT := build/app
PY := $(shell python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
ifneq ($(wildcard build/dev/usr/include/python$(PY)/Python.h),)
INCLUDE ?= build/dev/usr/include/python$(PY)
PYLIB ?= -l:libpython$(PY).so.1.0
endif
INCLUDE ?= $(shell python3 -c 'import sysconfig;print(sysconfig.get_path("include"))')
PYLIB ?= -lpython$(PY)
CFLAGS ?= -O2
MODULES := cli tui visuals library player desktop media
.PHONY: all catalog install test engine
all: speech $(OUT)/kairoify $(OUT)/kairoify-desktop $(MODULES:%=$(OUT)/%.so) catalog engine

$(OUT):
	mkdir -p $@
build/main.c: main.py | $(OUT)
	cython -3 --embed -o $@ $<
build/%.c: %.py | $(OUT)
	cython -3 -o $@ $<
$(OUT)/kairoify: build/main.c | $(OUT)
	$(CC) $(CFLAGS) -I$(INCLUDE) -o $@ $< $(PYLIB)
$(OUT)/kairoify-desktop: $(OUT)/kairoify
	ln -sf kairoify $@
$(OUT)/%.so: build/%.c | $(OUT)
	$(CC) $(CFLAGS) -fPIC -shared -I$(INCLUDE) -o $@ $<
catalog: | $(OUT)
	../gradlew -p . installDist
	cp -r build/install/kairoify-catalog/lib $(OUT)/
	cp ../art/kairoify-logo.png $(OUT)/icon.png
	cp ../app/src/main/res/raw/kairoify.mp3 $(OUT)/
	cp ../LICENSE ../NOTICE.md ../AUDIO.md $(OUT)/
build/python/.ready: ../core/ytdlp/requirements.txt
	python3 -m pip install --upgrade --target build/python -r $<
	touch $@
engine: build/python/.ready | $(OUT)
	cp engine.py ../core/ytdlp/src/main/python/kairoify_engine.py $(OUT)/
	cp -r build/python $(OUT)/
install: all
	mkdir -p "$(APP)" "$(PREFIX)/bin" "$(PREFIX)/share/applications" "$(PREFIX)/share/icons/hicolor/512x512/apps"
	cp -a $(OUT)/. "$(APP)/"
	ln -sfn "$(APP)/kairoify" "$(PREFIX)/bin/kairoify"
	ln -sfn "$(APP)/kairoify-desktop" "$(PREFIX)/bin/kairoify-desktop"
	cp $(OUT)/icon.png "$(PREFIX)/share/icons/hicolor/512x512/apps/kairoify.png"
	sed 's|@APP@|$(APP)|g' kairoify.desktop >"$(PREFIX)/share/applications/icu.kairo.Kairoify.desktop"
test: all
	python3 test_linux.py
	cd $(OUT) && PYTHONPATH=../.. python3 -m test_startup

.PHONY: speech
speech: | $(OUT)
	cmake -S . -B build/speech -DCMAKE_BUILD_TYPE=Release $(CMAKE_ARGS)
	cmake --build build/speech --target whisper-cli -j4
	cp build/speech/bin/whisper-cli build/speech/whisper-LICENSE $(OUT)/

.PHONY: test-desktop
test-desktop: all
	xvfb-run -a -s '-screen 0 1400x940x24' dbus-run-session -- env GTK_A11Y=none GDK_BACKEND=x11 GSK_RENDERER=cairo python3 test_filters.py
	xvfb-run -a -s '-screen 0 1400x940x24' dbus-run-session -- bash test_desktop.sh

.PHONY: test-tui
test-tui: all
	cd $(OUT) && PYTHONPATH=../.. python3 -m unittest test_visuals
	bash test_tui.sh
