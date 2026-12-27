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
LIGHT_TERRARIUM = light-terrarium-poly-octave

# The project Light Terrarium Poly Octave is made of, as a git submodule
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
build: build-gossiper build-tetr4-switch build-hept7-switch build-kill-switch build-range-octaver build-range-octaver-midi build-light-terrarium-poly-octave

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
	$(CC) src/range-octaver.c src/octaver/octaver-dsp.c src/octaver/divider.c src/octaver/note-filter.c src/hmi/range-octaver-widgets.c \
		  $(BUILD_C_FLAGS) $(LINK_FLAGS) -lm $(SHARED) -o resources/$(RANGE_OCTAVER).lv2/$(RANGE_OCTAVER)$(BINARY_EXT)

# Range Octaver MIDI: the processing of Range Octaver, told by a note detector (src/midi-octaver) which notes play
build-range-octaver-midi:
	$(CC) src/range-octaver-midi.c src/midi-octaver/features.c src/midi-octaver/model.c src/midi-octaver/notes.c \
		  src/midi-octaver/single.c src/midi-octaver/engine.c src/octaver/octaver-dsp.c src/octaver/divider.c src/octaver/note-filter.c src/hmi/range-octaver-widgets.c \
		  $(BUILD_C_FLAGS) $(LINK_FLAGS) -lm $(SHARED) -o resources/$(RANGE_OCTAVER_MIDI).lv2/$(RANGE_OCTAVER_MIDI)$(BINARY_EXT)

# Light Terrarium Poly Octave (src/light-terrarium/README.md): the effect of terrarium-poly-octave, from the submodule.
# `make submodules` fetches what is built
submodules:
	git submodule update --init $(TERRARIUM_UPSTREAM)
	git -C $(TERRARIUM_UPSTREAM) submodule update --init lib/q lib/gcem

# The modes "Optimized", "Fast" and "Fastest" are rewritten in C (lt-dsp.c). Built with -ffast-math, which is what lets the
# compiler use NEON for its vectors on the Duo and the Duo X, but without reassociation (LT_DSP_FLAGS, after the
# platform's flags): with it, the compiler of the Dwarf rounded the iterations of a loop in different ways, and the sound
# depended on the size of the host's blocks
LT_DSP_FLAGS = -fno-associative-math

# The mode "Original" is the project's own processing (lt-original.cpp). The compat headers give the compilers of the MOD
# units the little of C++20 it uses. Without -ffast-math, which made its filters blow up on a computer
LT_ORIGINAL_FLAGS = -std=gnu++14 -fno-fast-math -include src/light-terrarium/compat/cpp20.hpp \
		  -Isrc/light-terrarium/compat -I$(TERRARIUM_UPSTREAM) \
		  -I$(TERRARIUM_UPSTREAM)/lib/gcem/include -I$(TERRARIUM_UPSTREAM)/lib/q/q_lib/include

# On Windows the C++ runtime goes inside the binary: no DLL of ours to ship
ifeq ($(WIN32),true)
LT_LINK = -static
endif

# The project needs C++14 with variable templates and relaxed constexpr (GCC 5). The compiler of the MOD Duo is GCC 4.9:
# for it, copies of three headers of the project with the same arithmetic are made at build time and looked at first
# (src/light-terrarium/compat/old-compiler.sh; the submodule is not changed)
LT_OLD_COMPILER = $(shell echo | $(CXX) -std=gnu++14 -dM -E -x c++ - 2>/dev/null | grep -q __cpp_variable_templates || echo true)
LT_OLD_HEADERS = src/light-terrarium/old-compiler-headers
LT_OBJECTS = src/light-terrarium/plugin.o src/light-terrarium/lt-dsp.o src/light-terrarium/widgets.o src/light-terrarium/lt-original.o

build-light-terrarium-poly-octave:
	@test -f $(TERRARIUM_UPSTREAM)/util/OctaveGenerator.h -a -d $(TERRARIUM_UPSTREAM)/lib/gcem/include \
		|| { echo "terrarium-poly-octave is not there: make -C plugins submodules"; exit 1; }
	rm -rf $(LT_OLD_HEADERS)
	$(if $(LT_OLD_COMPILER),sh src/light-terrarium/compat/old-compiler.sh $(TERRARIUM_UPSTREAM) $(LT_OLD_HEADERS))
	$(CC) -c src/light-terrarium-poly-octave.c $(BUILD_C_FLAGS) -o src/light-terrarium/plugin.o
	$(CC) -c src/light-terrarium/lt-dsp.c $(BUILD_C_FLAGS) $(LT_DSP_FLAGS) -o src/light-terrarium/lt-dsp.o
	$(CC) -c src/hmi/terrarium-poly-octave-widgets.c $(BUILD_C_FLAGS) -o src/light-terrarium/widgets.o
	$(CXX) -c src/light-terrarium/lt-original.cpp $(BUILD_CXX_FLAGS) $(if $(LT_OLD_COMPILER),-I$(LT_OLD_HEADERS)) \
		$(LT_ORIGINAL_FLAGS) -o src/light-terrarium/lt-original.o
	$(CXX) $(LT_OBJECTS) $(LINK_FLAGS) -fno-fast-math $(LT_LINK) -lm $(SHARED) -o resources/$(LIGHT_TERRARIUM).lv2/$(LIGHT_TERRARIUM)$(BINARY_EXT)
	rm -rf $(LT_OBJECTS) $(LT_OLD_HEADERS)

# --------------------------------------------------------------

clean:
	rm -f $(TETR4_SWITCH).lv2/$(TETR4_SWITCH)$(LIB_EXT)
	rm -f $(HEPT7_SWITCH).lv2/$(HEPT7_SWITCH)$(LIB_EXT)
	rm -f $(GOSSIPER).lv2/$(GOSSIPER)$(LIB_EXT)
	rm -f $(KILL_SWITCH).lv2/$(KILL_SWITCH)$(LIB_EXT)
	rm -f $(RANGE_OCTAVER).lv2/$(RANGE_OCTAVER)$(LIB_EXT)
	rm -f $(RANGE_OCTAVER_MIDI).lv2/$(RANGE_OCTAVER_MIDI)$(LIB_EXT)
	rm -f $(LIGHT_TERRARIUM).lv2/$(LIGHT_TERRARIUM)$(LIB_EXT)

# --------------------------------------------------------------

# The installed TTLs and modgui are minified (tools/minify/minify.py); the sources in resources/ stay as written. A
# builder without Python 3 still installs the bundle, as it is, and says so
MINIFY_PYTHON ?= python3

define minify
	$(MINIFY_PYTHON) tools/minify/minify.py $(DESTDIR)$(PREFIX)/lib/lv2/$(1).lv2 || echo "warning: $(1).lv2 installed without minification"
endef

# --------------------------------------------------------------

# One target per plugin, so a package of the MOD store can install only its own bundle (the .so is built by build-<plugin>)
install-tetr4-switch:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(TETR4_SWITCH).lv2

	install -m 644 resources/$(TETR4_SWITCH).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(TETR4_SWITCH).lv2/
	install -m 644 resources/$(TETR4_SWITCH).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(TETR4_SWITCH).lv2/

	cp -r resources/$(TETR4_SWITCH).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(TETR4_SWITCH).lv2/
	$(call minify,$(TETR4_SWITCH))

install-hept7-switch:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(HEPT7_SWITCH).lv2

	install -m 644 resources/$(HEPT7_SWITCH).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(HEPT7_SWITCH).lv2/
	install -m 644 resources/$(HEPT7_SWITCH).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(HEPT7_SWITCH).lv2/

	cp -r resources/$(HEPT7_SWITCH).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(HEPT7_SWITCH).lv2/
	$(call minify,$(HEPT7_SWITCH))

install-gossiper:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(GOSSIPER).lv2

	install -m 644 resources/$(GOSSIPER).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(GOSSIPER).lv2/
	install -m 644 resources/$(GOSSIPER).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(GOSSIPER).lv2/

	cp -r resources/$(GOSSIPER).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(GOSSIPER).lv2/
	$(call minify,$(GOSSIPER))

install-kill-switch:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(KILL_SWITCH).lv2

	install -m 644 resources/$(KILL_SWITCH).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(KILL_SWITCH).lv2/
	install -m 644 resources/$(KILL_SWITCH).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(KILL_SWITCH).lv2/

	cp -r resources/$(KILL_SWITCH).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(KILL_SWITCH).lv2/
	$(call minify,$(KILL_SWITCH))

install-range-octaver:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER).lv2

	install -m 644 resources/$(RANGE_OCTAVER).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER).lv2/
	install -m 644 resources/$(RANGE_OCTAVER).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER).lv2/

	cp -r resources/$(RANGE_OCTAVER).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER).lv2/
	$(call minify,$(RANGE_OCTAVER))

install-range-octaver-midi:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER_MIDI).lv2

	install -m 644 resources/$(RANGE_OCTAVER_MIDI).lv2/*.so  $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER_MIDI).lv2/
	install -m 644 resources/$(RANGE_OCTAVER_MIDI).lv2/*.ttl $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER_MIDI).lv2/

	cp -r resources/$(RANGE_OCTAVER_MIDI).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(RANGE_OCTAVER_MIDI).lv2/
	$(call minify,$(RANGE_OCTAVER_MIDI))

# The license of the project the plugin is made of goes with its bundle, as the MIT License asks
install-light-terrarium-poly-octave:
	install -d $(DESTDIR)$(PREFIX)/lib/lv2/$(LIGHT_TERRARIUM).lv2

	install -m 644 resources/$(LIGHT_TERRARIUM).lv2/*.so resources/$(LIGHT_TERRARIUM).lv2/*.ttl \
		resources/$(LIGHT_TERRARIUM).lv2/LICENSE.txt $(DESTDIR)$(PREFIX)/lib/lv2/$(LIGHT_TERRARIUM).lv2/

	cp -r resources/$(LIGHT_TERRARIUM).lv2/modgui $(DESTDIR)$(PREFIX)/lib/lv2/$(LIGHT_TERRARIUM).lv2/
	$(call minify,$(LIGHT_TERRARIUM))

# (a sub-make, so that with -j nothing is installed before everything is built)
install: build
	$(MAKE) install-tetr4-switch install-hept7-switch install-gossiper install-kill-switch install-range-octaver install-range-octaver-midi install-light-terrarium-poly-octave

install-user: build
	install -d ~/.lv2/
	cp -r resources/$(TETR4_SWITCH).lv2/ ~/.lv2/$(TETR4_SWITCH).lv2
	cp -r resources/$(HEPT7_SWITCH).lv2/ ~/.lv2/$(HEPT7_SWITCH).lv2
	cp -r resources/$(GOSSIPER).lv2/ ~/.lv2/$(GOSSIPER).lv2
	cp -r resources/$(KILL_SWITCH).lv2/ ~/.lv2/$(KILL_SWITCH).lv2
	cp -r resources/$(RANGE_OCTAVER).lv2/ ~/.lv2/$(RANGE_OCTAVER).lv2
	cp -r resources/$(RANGE_OCTAVER_MIDI).lv2/ ~/.lv2/$(RANGE_OCTAVER_MIDI).lv2
	cp -r resources/$(LIGHT_TERRARIUM).lv2/ ~/.lv2/$(LIGHT_TERRARIUM).lv2

# --------------------------------------------------------------

uninstall-user:
	rm -r ~/.lv2/$(TETR4_SWITCH).lv2
	rm -r ~/.lv2/$(HEPT7_SWITCH).lv2
	rm -r ~/.lv2/$(GOSSIPER).lv2
	rm -r ~/.lv2/$(KILL_SWITCH).lv2
	rm -r ~/.lv2/$(RANGE_OCTAVER).lv2
	rm -r ~/.lv2/$(RANGE_OCTAVER_MIDI).lv2
	rm -r ~/.lv2/$(LIGHT_TERRARIUM).lv2

# --------------------------------------------------------------
