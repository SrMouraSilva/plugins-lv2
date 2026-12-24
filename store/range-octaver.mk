# Range Octaver: its own package of the MOD store, with only the bundle range-octaver.lv2.
# Upload this file at https://builder.mod.audio/buildroot with a MOD unit connected over USB (the builder takes one
# bundle per package, which is why every plugin of this repository has a recipe of its own: store/*.mk).
# Assembled from store/ of https://github.com/SrMouraSilva/plugins-lv2 -- keep the seven in step (see tools/store/pin.py).

# The commit of the repository that is built: it must exist on GitHub. Update it with `python3 tools/store/pin.py`.
RANGE_OCTAVER_VERSION = 366b224187b1f3fd31382c78588898ec9385b76b
RANGE_OCTAVER_SITE = https://github.com/SrMouraSilva/plugins-lv2.git
RANGE_OCTAVER_SITE_METHOD = git
RANGE_OCTAVER_BUNDLES = range-octaver.lv2

define RANGE_OCTAVER_BUILD_CMDS
	$(TARGET_MAKE_ENV) $(TARGET_CONFIGURE_OPTS) $(MAKE) -C $(@D)/plugins build-range-octaver
endef

# The bundle goes to the target (as make install does for the device) and is also copied next to the recipe, where
# builder.mod.audio looks for it after the build
define RANGE_OCTAVER_INSTALL_TARGET_CMDS
	$(TARGET_MAKE_ENV) $(MAKE) -C $(@D)/plugins install-range-octaver DESTDIR=$(TARGET_DIR)
	mkdir -p $($(PKG)_PKGDIR)
	cp -r $(TARGET_DIR)/usr/local/lib/lv2/range-octaver.lv2 $($(PKG)_PKGDIR)/
endef

$(eval $(generic-package))
