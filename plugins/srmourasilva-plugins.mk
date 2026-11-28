######################################
#
# gossiper, tetr4-switch, hept7-switch, kill-switch, range-octaver and the terrarium-poly-octave port
#
######################################

# where to find the source code - locally in this case
SRMOURASILVA_PLUGINS_SITE_METHOD = local
SRMOURASILVA_PLUGINS_SITE = $($(PKG)_PKGDIR)/

# even though this is a local build, we still need a version number
# bump this number if you need to force a rebuild
SRMOURASILVA_PLUGINS_VERSION = 20

# dependencies (list of other buildroot packages, separated by space)
#SRMOURASILVA_PLUGINS_DEPENDENCIES =

# LV2 bundles that this package generates (space separated list)
SRMOURASILVA_PLUGINS_BUNDLES = gossiper.lv2 tetr4-switch.lv2 hept7-switch.lv2 kill-switch.lv2 range-octaver.lv2
# The Terrarium port needs GCC 5 or newer, which the MOD Duo does not have (see the Makefile). The builder reads the line
# above as the bundles that must exist: this one is only added where the port is built
ifeq ($(BR2_TOOLCHAIN_GCC_AT_LEAST_5),y)
SRMOURASILVA_PLUGINS_BUNDLES += terrarium-poly-octave.lv2
endif

# call make with the current arguments and path. "$(@D)" is the build directory.
#SRMOURASILVA_PLUGINS_TARGET_MAKE = $(TARGET_MAKE_ENV) $(TARGET_CONFIGURE_OPTS) $(MAKE) -C $(@D)/source
#SRMOURASILVA_PLUGINS_TARGET_MAKE = $(TARGET_MAKE_ENV) $(TARGET_CONFIGURE_OPTS) $(MAKE) -C $(@D)/src/tetr4-switch.lv2/
SRMOURASILVA_PLUGINS_TARGET_MAKE = $(TARGET_MAKE_ENV) $(TARGET_CONFIGURE_OPTS) $(MAKE) -C $(@D)/


# build command
define SRMOURASILVA_PLUGINS_BUILD_CMDS
	$(SRMOURASILVA_PLUGINS_TARGET_MAKE)
endef

# install command
define SRMOURASILVA_PLUGINS_INSTALL_TARGET_CMDS
	$(SRMOURASILVA_PLUGINS_TARGET_MAKE) install DESTDIR=$(TARGET_DIR)
endef


# import everything else from the buildroot generic package
$(eval $(generic-package))
