#!/usr/bin/make -f
# Based on https://github.com/moddevices/mod-lv2-examples/blob/76653e0/examples/eg-amp.lv2/Makefile
# --------------------------------- #

include Makefile.mk

TETR4_SWITCH = tetr4-switch
HEPT7_SWITCH = hept7-switch
GOSSIPER = gossiper
KILL_SWITCH = kill-switch
RANGE_OCTAVER = range-octaver
RANGE_OCTAVER_MIDI = range-octaver-midi
TERRARIUM_POLY_OCTAVE = terrarium-poly-octave
MOD_TERRARIUM = mod-terrarium-poly-octave

# The project the Terrarium port is made of, as a git submodule: `make submodules` fetches what is built
TERRARIUM_UPSTREAM = external/terrarium-poly-octave

# Tetr4 Switch and Hept7 Switch are the same code base, sized by -DHEPT7_SWITCH (see src/config.h)
SWITCH_SOURCES = src/utils/utils.c \
		  src/lv2/controller/lv2-controller.c src/lv2/controller/lv2-hmi-extension.c src/lv2/controller/lv2-widgets.c \
		  src/model/controller.c \
		  src/tetr4-switch.c

HEADERS=$(shell find -type f -name '*.h')
SOURCES=$(shell find -type f -name '*.c')
OBJECTS=$(shell find -type f -name '*.o')

# --------------------------------------------------------------
# The extension of the binary that is built. `.so` is what the bundles say (manifest.ttl) and what the MOD units load;
# the desktop builds (tools/desktop/package.py, for MOD Desktop) build with BINARY_EXT=.dylib (macOS) or .dll (Windows)
# and write the same extension in the manifest of their copy of the bundle.

BINARY_EXT ?= .so

# --------------------------------------------------------------
# Installation path

PREFIX  ?= /usr/local
DESTDIR ?=

INSTALL_PATH = /usr/local/lib/lv2
#COMPLETE_INSTALL_PATH = $(DESTDIR)$(INSTALL_PATH)/$(TETR4_SWITCH).lv2

# --------------------------------------------------------------
# Default target is to build all plugins

all: build
#build: build-gossiper
#build: build-tetr4-switch
build: build-gossiper build-tetr4-switch build-hept7-switch build-kill-switch build-range-octaver build-range-octaver-midi build-terrarium-poly-octave build-mod-terrarium-poly-octave

build-tetr4-switch:
	$(CC) $(SWITCH_SOURCES) \
		  $(BUILD_C_FLAGS) $(LINK_FLAGS) -lm $(SHARED) -o resources/$(TETR4_SWITCH).lv2/$(TETR4_SWITCH)$(BINARY_EXT)

build-hept7-switch:
	$(CC) $(SWITCH_SOURCES) -DHEPT7_SWITCH \
		  $(BUILD_C_FLAGS) $(LINK_FLAGS) -lm $(SHARED) -o resources/$(HEPT7_SWITCH).lv2/$(HEPT7_SWITCH)$(BINARY_EXT)

build-gossiper:
	$(CC) src/utils/utils.c \
		  src/lv2/gossiper/lv2-gossiper.c src/lv2/gossiper/lv2-hmi-gossiper.c src/lv2/gossiper/lv2-gossiper-widgets.c \
		  src/model/gossiper.c \
		  src/gossiper.c \
		  $(BUILD_C_FLAGS) $(LINK_FLAGS) -lm $(SHARED) -o resources/$(GOSSIPER).lv2/$(GOSSIPER)$(BINARY_EXT)

# Kill Switch shares no code with the others (only the display widgets' headers, src/hmi/): its own file, its widgets, and LV2's core header
build-kill-switch:
	$(CC) src/kill-switch.c src/hmi/kill-switch-widgets.c \
		  $(BUILD_C_FLAGS) $(LINK_FLAGS) -lm $(SHARED) -o resources/$(KILL_SWITCH).lv2/$(KILL_SWITCH)$(BINARY_EXT)

# Range Octaver shares no code with the others: the LV2 plugin and its signal processing
build-range-octaver:
	$(CC) src/range-octaver.c src/octaver/octaver-dsp.c src/hmi/range-octaver-widgets.c \
		  $(BUILD_C_FLAGS) $(LINK_FLAGS) -lm $(SHARED) -o resources/$(RANGE_OCTAVER).lv2/$(RANGE_OCTAVER)$(BINARY_EXT)

# Range Octaver MIDI: the processing of Range Octaver, told by a note detector (src/midi-octaver) which notes play
build-range-octaver-midi:
	$(CC) src/range-octaver-midi.c src/midi-octaver/features.c src/midi-octaver/model.c src/midi-octaver/notes.c \
		  src/midi-octaver/engine.c src/octaver/octaver-dsp.c src/hmi/range-octaver-widgets.c \
		  $(BUILD_C_FLAGS) $(LINK_FLAGS) -lm $(SHARED) -o resources/$(RANGE_OCTAVER_MIDI).lv2/$(RANGE_OCTAVER_MIDI)$(BINARY_EXT)

# Mod Terrarium Poly Octave: the octaves of terrarium-poly-octave rewritten in C for the MOD units (src/mod-terrarium), with
# its own copy of the project's filters, so it needs no submodule. It is built with -ffast-math, which is what lets the
# compiler use NEON for its vectors on the Duo and the Duo X; the tests run on those binaries (tools/octaver-test).
# Without reassociation (MOD_TERRARIUM_FLAGS, after the platform's flags): with it, the compiler of the Dwarf rounded
# the iterations of a loop in different ways, and the sound depended on the size of the host's blocks
MOD_TERRARIUM_FLAGS = -fno-associative-math
build-mod-terrarium-poly-octave:
	$(CC) src/mod-terrarium-poly-octave.c src/mod-terrarium/mt-dsp.c src/hmi/terrarium-poly-octave-widgets.c \
		  $(BUILD_C_FLAGS) $(MOD_TERRARIUM_FLAGS) $(LINK_FLAGS) -lm $(SHARED) -o resources/$(MOD_TERRARIUM).lv2/$(MOD_TERRARIUM)$(BINARY_EXT)

# An LV2 port of terrarium-poly-octave (src/terrarium-poly-octave/README.md): the project's own processing, from the submodule,
# with the wrapper of this repository. The compat headers give the compilers of the MOD units (GCC 7) the little of C++20 it
# uses. Without -ffast-math, which made its filters blow up on a computer
submodules:
	git submodule update --init $(TERRARIUM_UPSTREAM)
	git -C $(TERRARIUM_UPSTREAM) submodule update --init lib/q lib/gcem

TERRARIUM_FLAGS = -std=gnu++14 -fno-fast-math -include src/terrarium-poly-octave/compat/cpp20.hpp \
		  -Isrc/terrarium-poly-octave/compat -I$(TERRARIUM_UPSTREAM) \
		  -I$(TERRARIUM_UPSTREAM)/lib/gcem/include -I$(TERRARIUM_UPSTREAM)/lib/q/q_lib/include

# The display widget of the port is C, compiled on its own and linked with the C++ wrapper
TERRARIUM_WIDGETS_OBJECT = src/hmi/terrarium-poly-octave-widgets.o

# On Windows the C++ runtime goes inside the binary: no DLL of ours to ship
ifeq ($(WIN32),true)
TERRARIUM_LINK = -static
endif

# The project needs C++14 with variable templates and relaxed constexpr (GCC 5). The compiler of the MOD Duo is GCC 4.9:
# for it, copies of three headers of the project with the same arithmetic are made at build time and looked at first
# (src/terrarium-poly-octave/compat/old-compiler.sh; the submodule is not changed)
TERRARIUM_OLD_COMPILER = $(shell echo | $(CXX) -std=gnu++14 -dM -E -x c++ - 2>/dev/null | grep -q __cpp_variable_templates || echo true)
TERRARIUM_OLD_HEADERS = src/terrarium-poly-octave/old-compiler-headers

build-terrarium-poly-octave:
	@test -f $(TERRARIUM_UPSTREAM)/util/OctaveGenerator.h -a -d $(TERRARIUM_UPSTREAM)/lib/gcem/include \
		|| { echo "terrarium-poly-octave is not there: make -C plugins submodules"; exit 1; }
	rm -rf $(TERRARIUM_OLD_HEADERS)
	$(if $(TERRARIUM_OLD_COMPILER),sh src/terrarium-poly-octave/compat/old-compiler.sh $(TERRARIUM_UPSTREAM) $(TERRARIUM_OLD_HEADERS))
	$(CC) -c src/hmi/terrarium-poly-octave-widgets.c $(BUILD_C_FLAGS) -o $(TERRARIUM_WIDGETS_OBJECT)
	$(CXX) src/terrarium-poly-octave/lv2-terrarium-poly-octave.cpp $(TERRARIUM_WIDGETS_OBJECT) \
		$(BUILD_CXX_FLAGS) $(if $(TERRARIUM_OLD_COMPILER),-I$(TERRARIUM_OLD_HEADERS)) $(TERRARIUM_FLAGS) $(LINK_FLAGS) $(TERRARIUM_LINK) -lm $(SHARED) -o resources/$(TERRARIUM_POLY_OCTAVE).lv2/$(TERRARIUM_POLY_OCTAVE)$(BINARY_EXT)
	rm -rf $(TERRARIUM_WIDGETS_OBJECT) $(TERRARIUM_OLD_HEADERS)

# --------------------------------------------------------------

clean:
	rm -f $(TETR4_SWITCH).lv2/$(TETR4_SWITCH)$(LIB_EXT)
	rm -f $(HEPT7_SWITCH).lv2/$(HEPT7_SWITCH)$(LIB_EXT)
	rm -f $(GOSSIPER).lv2/$(GOSSIPER)$(LIB_EXT)
	rm -f $(KILL_SWITCH).lv2/$(KILL_SWITCH)$(LIB_EXT)
	rm -f $(RANGE_OCTAVER).lv2/$(RANGE_OCTAVER)$(LIB_EXT)
	rm -f $(RANGE_OCTAVER_MIDI).lv2/$(RANGE_OCTAVER_MIDI)$(LIB_EXT)
	rm -f $(TERRARIUM_POLY_OCTAVE).lv2/$(TERRARIUM_POLY_OCTAVE)$(LIB_EXT)
	rm -f $(MOD_TERRARIUM).lv2/$(MOD_TERRARIUM)$(LIB_EXT)

# --------------------------------------------------------------

# One target per plugin, so a package of the MOD store can install only its own bundle (the .so is built by build-<plugin>)
install-tetr4-switch:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(TETR4_SWITCH).lv2

	install -m 644 resources/$(TETR4_SWITCH).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(TETR4_SWITCH).lv2/
	install -m 644 resources/$(TETR4_SWITCH).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(TETR4_SWITCH).lv2/

	cp -r resources/$(TETR4_SWITCH).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(TETR4_SWITCH).lv2/

install-hept7-switch:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(HEPT7_SWITCH).lv2

	install -m 644 resources/$(HEPT7_SWITCH).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(HEPT7_SWITCH).lv2/
	install -m 644 resources/$(HEPT7_SWITCH).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(HEPT7_SWITCH).lv2/

	cp -r resources/$(HEPT7_SWITCH).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(HEPT7_SWITCH).lv2/

install-gossiper:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(GOSSIPER).lv2

	install -m 644 resources/$(GOSSIPER).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(GOSSIPER).lv2/
	install -m 644 resources/$(GOSSIPER).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(GOSSIPER).lv2/

	cp -r resources/$(GOSSIPER).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(GOSSIPER).lv2/

install-kill-switch:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(KILL_SWITCH).lv2

	install -m 644 resources/$(KILL_SWITCH).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(KILL_SWITCH).lv2/
	install -m 644 resources/$(KILL_SWITCH).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(KILL_SWITCH).lv2/

	cp -r resources/$(KILL_SWITCH).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(KILL_SWITCH).lv2/

install-range-octaver:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER).lv2

	install -m 644 resources/$(RANGE_OCTAVER).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER).lv2/
	install -m 644 resources/$(RANGE_OCTAVER).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER).lv2/

	cp -r resources/$(RANGE_OCTAVER).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER).lv2/

install-range-octaver-midi:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER_MIDI).lv2

	install -m 644 resources/$(RANGE_OCTAVER_MIDI).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER_MIDI).lv2/
	install -m 644 resources/$(RANGE_OCTAVER_MIDI).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER_MIDI).lv2/

	cp -r resources/$(RANGE_OCTAVER_MIDI).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER_MIDI).lv2/

# The license of the ported project goes with its bundle, as the MIT License asks
TERRARIUM_INSTALLED = $(DESTDIR)$(PREFIX)/lib/lv2/$(TERRARIUM_POLY_OCTAVE).lv2

install-terrarium-poly-octave:
	install -d $(TERRARIUM_INSTALLED)

	install -m 644 resources/$(TERRARIUM_POLY_OCTAVE).lv2/*.so resources/$(TERRARIUM_POLY_OCTAVE).lv2/*.ttl \
		resources/$(TERRARIUM_POLY_OCTAVE).lv2/LICENSE.txt $(TERRARIUM_INSTALLED)/

	cp -r resources/$(TERRARIUM_POLY_OCTAVE).lv2/modgui $(TERRARIUM_INSTALLED)/

install-mod-terrarium-poly-octave:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(MOD_TERRARIUM).lv2

	install -m 644 resources/$(MOD_TERRARIUM).lv2/*.so resources/$(MOD_TERRARIUM).lv2/*.ttl \
		resources/$(MOD_TERRARIUM).lv2/LICENSE.txt $(DESTDIR)$(PREFIX)/lib/lv2/$(MOD_TERRARIUM).lv2/

	cp -r resources/$(MOD_TERRARIUM).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(MOD_TERRARIUM).lv2/

# (a sub-make, so that with -j nothing is installed before everything is built)
install: build
	$(MAKE) install-tetr4-switch install-hept7-switch install-gossiper install-kill-switch install-range-octaver install-range-octaver-midi install-terrarium-poly-octave install-mod-terrarium-poly-octave

install-user: build
	install -d ~/.lv2/
	cp -r resources/$(TETR4_SWITCH).lv2/ ~/.lv2/$(TETR4_SWITCH).lv2
	cp -r resources/$(HEPT7_SWITCH).lv2/ ~/.lv2/$(HEPT7_SWITCH).lv2
	cp -r resources/$(GOSSIPER).lv2/ ~/.lv2/$(GOSSIPER).lv2
	cp -r resources/$(KILL_SWITCH).lv2/ ~/.lv2/$(KILL_SWITCH).lv2
	cp -r resources/$(RANGE_OCTAVER).lv2/ ~/.lv2/$(RANGE_OCTAVER).lv2
	cp -r resources/$(RANGE_OCTAVER_MIDI).lv2/ ~/.lv2/$(RANGE_OCTAVER_MIDI).lv2
	cp -r resources/$(TERRARIUM_POLY_OCTAVE).lv2/ ~/.lv2/$(TERRARIUM_POLY_OCTAVE).lv2
	cp -r resources/$(MOD_TERRARIUM).lv2/ ~/.lv2/$(MOD_TERRARIUM).lv2

# --------------------------------------------------------------

uninstall-user:
	rm -r ~/.lv2/$(TETR4_SWITCH).lv2
	rm -r ~/.lv2/$(HEPT7_SWITCH).lv2
	rm -r ~/.lv2/$(GOSSIPER).lv2
	rm -r ~/.lv2/$(KILL_SWITCH).lv2
	rm -r ~/.lv2/$(RANGE_OCTAVER).lv2
	rm -r ~/.lv2/$(RANGE_OCTAVER_MIDI).lv2
	rm -r ~/.lv2/$(TERRARIUM_POLY_OCTAVE).lv2
	rm -r ~/.lv2/$(MOD_TERRARIUM).lv2

# --------------------------------------------------------------
