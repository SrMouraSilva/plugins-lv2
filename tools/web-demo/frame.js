/* Copyright 2021-2026 Paulo Mateus -- SPDX-License-Identifier: Apache-2.0

   Runs in the frame of a demo, before host.js of the interactive manuals, and puts the real plugin where that host has a simulated one.
   It stands between the host and the script of the plugin (window.__IX_METHOD__):
     * a value the interface sets, or one the host sets (a factory preset, the drawn controller), goes to the plugin: Live.onSet;
     * what the plugin changes (Live.fromPlugin) reaches the interface as a change of the port, as it does in MOD UI. */
(function () {
  'use strict';

  var script = window.__IX_METHOD__;
  var values = {};
  window.__IX__.ports.forEach(function (port) { values[port.symbol] = port.default; });
  var fromPlugin = false;

  var Live = window.Live = {
    values: values,
    onSet: function () {},
    fromPlugin: function (symbol, value) {
      fromPlugin = true;
      try { window.Host.send({ type: 'change', symbol: symbol, value: value }); } finally { fromPlugin = false; }
    },
  };

  window.__IX_METHOD__ = function (event, funcs) {
    if (event.type === 'change' && event.symbol !== undefined) {
      values[event.symbol] = event.value;
      if (!fromPlugin) { Live.onSet(event.symbol, event.value); }
    }
    script(event, Object.assign({}, funcs, {
      set_port_value: function (symbol, value) {
        if (values[symbol] == value) { return; }    // as MOD UI: nothing is sent for the value the port has
        values[symbol] = value;
        Live.onSet(symbol, value);
      },
    }));
  };
})();
