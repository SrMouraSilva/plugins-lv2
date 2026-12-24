/* Copyright 2021-2026 Paulo Mateus -- SPDX-License-Identifier: Apache-2.0

   The animations on the cards of the landing page. A card shows a still picture; one card at a time plays its animation: the one under
   the pointer, else the one nearest to the middle of the screen. Its button pauses them all (or plays that card). Nothing moves by
   itself for who asked their system for less motion. */
(function () {
  'use strict';

  var cards = [].map.call(document.querySelectorAll('.plugin-media'), function (media) {
    var picture = media.querySelector('img');
    return { media: media, picture: picture, button: media.querySelector('button'), still: picture.getAttribute('src'), name: media.dataset.name };
  });
  var playing = !(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
  var active = null, due = 0;

  function draw() {
    cards.forEach(function (card) {
      var on = playing && card === active;
      card.media.classList.toggle('is-playing', on);
      card.button.setAttribute('aria-label', (on ? 'Pause' : 'Play') + ' the animation of ' + card.name);
      if (!on) { if (card.picture.getAttribute('src') !== card.still) { card.picture.src = card.still; } return; }
      // Loaded apart first, so that the card never goes blank
      var next = new Image();
      next.onload = function () { if (playing && card === active && card.picture.getAttribute('src') === card.still) { card.picture.src = card.media.dataset.animation; } };
      next.src = card.media.dataset.animation;
    });
  }
  function choose(card) { if (card !== active) { active = card; draw(); } }
  function nearest() {
    due = 0;
    var best = null, distance = Infinity;
    cards.forEach(function (card) {
      var r = card.media.getBoundingClientRect(), away = Math.abs(r.top + r.height / 2 - innerHeight / 2);
      if (r.bottom > 0 && r.top < innerHeight && away < distance - 1) { best = card; distance = away; }
    });
    choose(best);
  }
  function later() { clearTimeout(due); due = setTimeout(nearest, 150); }

  cards.forEach(function (card) {
    card.button.hidden = false;
    card.media.closest('.plugin').addEventListener('pointerenter', function (event) { if (event.pointerType === 'mouse') { clearTimeout(due); choose(card); } });
    card.button.addEventListener('click', function () {
      playing = !(playing && card === active);
      active = card;
      draw();
    });
  });
  addEventListener('scroll', later, { passive: true });
  addEventListener('resize', later);
  draw();
  nearest();
})();
