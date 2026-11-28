#!/usr/bin/make -f
# Based on https://github.com/moddevices/mod-lv2-examples/blob/76653e0/examples/eg-amp.lv2/Makefile
# --------------------------------- #

include Makefile.mk

TETR4_SWITCH = tetr4-switch
HEPT7_SWITCH = hept7-switch
GOSSIPER = gossiper
KILL_SWITCH = kill-switch
RANGE_OCTAVER = range-octaver
TERRARIUM_POLY_OCTAVE = terrarium-poly-octave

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
build: build-gossiper build-tetr4-switch build-hept7-switch build-kill-switch build-range-octaver build-terrarium-poly-octave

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

# The project needs C++14 with variable templates and relaxed constexpr: GCC 5 or newer. The compiler of the MOD Duo is
# GCC 4.9, so there the port is left out (the other plugins are built as usual)
TERRARIUM_SUPPORTED = $(shell echo | $(CXX) -std=gnu++14 -dM -E -x c++ - 2>/dev/null | grep -c __cpp_variable_templates)

build-terrarium-poly-octave:
	@if [ "$(TERRARIUM_SUPPORTED)" = 0 ]; then \
		echo "terrarium-poly-octave: left out, this compiler is too old for it ($(CXX))"; \
	else \
		test -f $(TERRARIUM_UPSTREAM)/util/OctaveGenerator.h -a -d $(TERRARIUM_UPSTREAM)/lib/gcem/include \
			|| { echo "terrarium-poly-octave is not there: make -C plugins submodules"; exit 1; }; \
		set -ex; \
		$(CC) -c src/hmi/terrarium-poly-octave-widgets.c $(BUILD_C_FLAGS) -o $(TERRARIUM_WIDGETS_OBJECT); \
		$(CXX) src/terrarium-poly-octave/lv2-terrarium-poly-octave.cpp $(TERRARIUM_WIDGETS_OBJECT) \
			$(BUILD_CXX_FLAGS) $(TERRARIUM_FLAGS) $(LINK_FLAGS) $(TERRARIUM_LINK) -lm $(SHARED) -o resources/$(TERRARIUM_POLY_OCTAVE).lv2/$(TERRARIUM_POLY_OCTAVE)$(BINARY_EXT); \
		rm -f $(TERRARIUM_WIDGETS_OBJECT); \
	fi

# --------------------------------------------------------------

clean:
	rm -f $(TETR4_SWITCH).lv2/$(TETR4_SWITCH)$(LIB_EXT)
	rm -f $(HEPT7_SWITCH).lv2/$(HEPT7_SWITCH)$(LIB_EXT)
	rm -f $(GOSSIPER).lv2/$(GOSSIPER)$(LIB_EXT)
	rm -f $(KILL_SWITCH).lv2/$(KILL_SWITCH)$(LIB_EXT)
	rm -f $(RANGE_OCTAVER).lv2/$(RANGE_OCTAVER)$(LIB_EXT)
	rm -f $(TERRARIUM_POLY_OCTAVE).lv2/$(TERRARIUM_POLY_OCTAVE)$(LIB_EXT)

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

# The license of the ported project goes with its bundle, as the MIT License asks. Nothing is installed where the port
# was left out (see build-terrarium-poly-octave)
TERRARIUM_INSTALLED = $(DESTDIR)$(PREFIX)/lib/lv2/$(TERRARIUM_POLY_OCTAVE).lv2

install-terrarium-poly-octave:
	@if [ "$(TERRARIUM_SUPPORTED)" = 0 ]; then \
		echo "terrarium-poly-octave: not installed, this compiler is too old for it"; \
	else \
		set -ex; \
		install -d $(TERRARIUM_INSTALLED); \
		install -m 644 resources/$(TERRARIUM_POLY_OCTAVE).lv2/*.so resources/$(TERRARIUM_POLY_OCTAVE).lv2/*.ttl \
			resources/$(TERRARIUM_POLY_OCTAVE).lv2/LICENSE.txt $(TERRARIUM_INSTALLED)/; \
		cp -r resources/$(TERRARIUM_POLY_OCTAVE).lv2/modgui $(TERRARIUM_INSTALLED)/; \
	fi

# (a sub-make, so that with -j nothing is installed before everything is built)
install: build
	$(MAKE) install-tetr4-switch install-hept7-switch install-gossiper install-kill-switch install-range-octaver install-terrarium-poly-octave

install-user: build
	install -d ~/.lv2/
	cp -r resources/$(TETR4_SWITCH).lv2/ ~/.lv2/$(TETR4_SWITCH).lv2
	cp -r resources/$(HEPT7_SWITCH).lv2/ ~/.lv2/$(HEPT7_SWITCH).lv2
	cp -r resources/$(GOSSIPER).lv2/ ~/.lv2/$(GOSSIPER).lv2
	cp -r resources/$(KILL_SWITCH).lv2/ ~/.lv2/$(KILL_SWITCH).lv2
	cp -r resources/$(RANGE_OCTAVER).lv2/ ~/.lv2/$(RANGE_OCTAVER).lv2
	cp -r resources/$(TERRARIUM_POLY_OCTAVE).lv2/ ~/.lv2/$(TERRARIUM_POLY_OCTAVE).lv2

# --------------------------------------------------------------

uninstall-user:
	rm -r ~/.lv2/$(TETR4_SWITCH).lv2
	rm -r ~/.lv2/$(HEPT7_SWITCH).lv2
	rm -r ~/.lv2/$(GOSSIPER).lv2
	rm -r ~/.lv2/$(KILL_SWITCH).lv2
	rm -r ~/.lv2/$(RANGE_OCTAVER).lv2
	rm -r ~/.lv2/$(TERRARIUM_POLY_OCTAVE).lv2

# --------------------------------------------------------------
