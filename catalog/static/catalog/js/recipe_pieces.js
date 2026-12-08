/*
 * Recipe inline in the Django Admin: for a piece ingredient (eggs), offer the percentages that
 * give a whole number of pieces in the current batch size, as a dropdown on the percentage box.
 * The server applies the same rule (catalog.validators.validate_whole_pieces); this only helps
 * the admin pick a valid value.
 *
 * Exact arithmetic with BigInt, like the server's Decimal: weights and the batch size have at
 * most three decimals, so both are scaled to whole milligrams first.
 */
(function () {
  "use strict";

  function toMilli(text) {
    const match = /^\s*(\d+)(?:\.(\d*))?\s*$/.exec(text || "");
    if (!match) return null;
    const fraction = ((match[2] || "") + "000").slice(0, 3);
    const value = BigInt(match[1]) * 1000n + BigInt(fraction);
    return value > 0n ? value : null;
  }

  // Like catalog.costing.MAX_PIECE_CHOICES: a long list helps nobody pick.
  const MAX_PIECE_CHOICES = 100n;

  // [[pieces, "12.34"], ...] for each whole count of pieces up to 100% of the batch (at most 100).
  function pieceChoices(weightText, batchText) {
    const weight = toMilli(weightText);
    const batch = toMilli(batchText);
    if (weight === null || batch === null) return [];
    const choices = [];
    for (let pieces = 1n; pieces <= MAX_PIECE_CHOICES; pieces++) {
      // percentage x 100, rounded half up: pieces x weight / batch x 100 x 100
      const numerator = pieces * weight * 10000n;
      const hundredths = (2n * numerator + batch) / (2n * batch);
      if (hundredths > 10000n) break;
      const text = `${hundredths / 100n}.${String(hundredths % 100n).padStart(2, "0")}`;
      choices.push([Number(pieces), text]);
    }
    return choices;
  }

  function update(percentInput) {
    const weights = JSON.parse(percentInput.dataset.pieceWeights || "{}");
    const prefix = percentInput.id.replace(/-percentage$/, "");
    const ingredient = document.getElementById(`${prefix}-ingredient`);
    const batch = document.getElementById("id_batch_size");
    const listId = `${percentInput.id}-pieces`;
    let list = document.getElementById(listId);
    const weight = ingredient && weights[ingredient.value];
    const choices = weight && batch ? pieceChoices(weight, batch.value) : [];
    if (!choices.length) {
      percentInput.removeAttribute("list");
      if (list) list.remove();
      return;
    }
    if (!list) {
      list = document.createElement("datalist");
      list.id = listId;
      percentInput.after(list);
    }
    list.replaceChildren(
      ...choices.map(([pieces, pct]) => {
        const option = document.createElement("option");
        option.value = pct;
        option.label = `${pieces} piece${pieces === 1 ? "" : "s"}`;
        return option;
      })
    );
    percentInput.setAttribute("list", listId);
  }

  function updateAll() {
    document.querySelectorAll("input[data-piece-weights]").forEach(update);
  }

  if (typeof window !== "undefined" && window.document) {
    window.recipePieces = { pieceChoices };
    document.addEventListener("DOMContentLoaded", function () {
      updateAll();
      const $ = window.django && window.django.jQuery;
      // The ingredient box is a select2 autocomplete: it signals changes through jQuery.
      if ($) $(document).on("change", "select[id$='-ingredient']", updateAll);
      document.addEventListener("input", function (event) {
        if (event.target.id === "id_batch_size") updateAll();
      });
      document.addEventListener("formset:added", updateAll);
    });
  }
  if (typeof module !== "undefined") module.exports = { pieceChoices };
})();
