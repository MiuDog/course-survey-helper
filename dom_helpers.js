(() => {
  if (window.__surveyHelpersLoaded) return;
  window.__surveyHelpersLoaded = true;

  const cleanText = (s) => (s || "").replace(/\s+/g, " ").trim();

  function isElementVisible(el) {
    if (!el || !el.ownerDocument) return false;
    const win = el.ownerDocument.defaultView || window;
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const style = win.getComputedStyle(cur);
      if (style.display === "none" || style.visibility === "hidden") return false;
      cur = cur.parentElement;
    }
    return true;
  }

  function isChoiceUsable(el) {
    if (!el || el.disabled) return false;
    if (isElementVisible(el)) return true;
    const doc = el.ownerDocument;
    if (el.id) {
      const lbl = doc.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (lbl && isElementVisible(lbl)) return true;
    }
    const wrapLbl = el.closest("label");
    return Boolean(wrapLbl && isElementVisible(wrapLbl));
  }

  function getOptionLabel(input) {
    const doc = input.ownerDocument;
    if (input.id) {
      const lbl = doc.querySelector(`label[for="${CSS.escape(input.id)}"]`);
      if (lbl) {
        const t = cleanText(lbl.innerText || lbl.textContent);
        if (t) return t;
      }
    }
    const wrapLbl = input.closest("label");
    if (wrapLbl) {
      const t = cleanText(wrapLbl.innerText || wrapLbl.textContent);
      if (t) return t;
    }
    if (input.nextSibling && input.nextSibling.nodeType === 3) {
      const t = cleanText(input.nextSibling.textContent);
      if (t) return t;
    }
    const nextEl = input.nextElementSibling;
    if (
      nextEl &&
      ["LABEL", "SPAN"].includes(nextEl.tagName) &&
      !nextEl.querySelector("input, textarea, select")
    ) {
      const t = cleanText(nextEl.innerText || nextEl.textContent);
      if (t) return t;
    }
    return cleanText(input.value);
  }

  function isLegalCheckbox(cb) {
    const combined = `${getOptionLabel(cb)} ${cleanText(cb.parentElement?.textContent)}`;
    return (
      combined.includes("不當的言詞") ||
      combined.includes("侮辱或毀謗") ||
      combined.includes("法律責任")
    );
  }

  function isExcludedMultiOption(cb) {
    const label = getOptionLabel(cb);
    if (/(其他|其它|請說明|以上皆非|以上皆無|^無$|^[A-Z0-9][\.\、\s]*無$)/i.test(label)) {
      return true;
    }
    const itemWrap = cb.closest(".form-check, li, label");
    if (
      itemWrap &&
      itemWrap.querySelectorAll('input[type="checkbox"]').length === 1 &&
      itemWrap.querySelector('input[type="text"]')
    ) {
      return true;
    }
    return false;
  }

  function setNativeValue(el, value) {
    const proto =
      el.tagName === "TEXTAREA"
        ? HTMLTextAreaElement.prototype
        : HTMLInputElement.prototype;
    const desc = Object.getOwnPropertyDescriptor(proto, "value");
    if (desc && desc.set) desc.set.call(el, value);
    else el.value = value;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.dispatchEvent(new KeyboardEvent("keyup", { bubbles: true }));
  }

  function setCheckboxState(cb, shouldCheck) {
    if (cb.checked === shouldCheck) return;
    cb.click();
    if (cb.checked !== shouldCheck) {
      const lbl =
        (cb.id && document.querySelector(`label[for="${CSS.escape(cb.id)}"]`)) ||
        cb.closest("label");
      if (lbl) lbl.click();
    }
    if (cb.checked !== shouldCheck) {
      cb.checked = shouldCheck;
      cb.dispatchEvent(new Event("input", { bubbles: true }));
      cb.dispatchEvent(new Event("change", { bubbles: true }));
    }
  }

  function selectRadio(radio) {
    if (!radio) return;
    if (!radio.checked) {
      radio.click();
      if (!radio.checked) {
        const lbl =
          (radio.id && document.querySelector(`label[for="${CSS.escape(radio.id)}"]`)) ||
          radio.closest("label");
        if (lbl) lbl.click();
      }
      if (!radio.checked) radio.checked = true;
    }
    radio.dispatchEvent(new Event("input", { bubbles: true }));
    radio.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function getOptionStartNode(cb) {
    const wrapLbl = cb.closest("label");
    if (wrapLbl) return wrapLbl;
    if (cb.id) {
      const lbl = document.querySelector(`label[for="${CSS.escape(cb.id)}"]`);
      if (lbl && cb.compareDocumentPosition(lbl) & Node.DOCUMENT_POSITION_PRECEDING) return lbl;
    }
    return cb;
  }

  function getOptionEndNode(cb) {
    if (cb.id) {
      const lbl = document.querySelector(`label[for="${CSS.escape(cb.id)}"]`);
      if (lbl && cb.compareDocumentPosition(lbl) & Node.DOCUMENT_POSITION_FOLLOWING) return lbl;
    }
    const wrapLbl = cb.closest("label");
    if (wrapLbl) return wrapLbl;
    const nextEl = cb.nextElementSibling;
    if (
      nextEl &&
      ["LABEL", "SPAN"].includes(nextEl.tagName) &&
      !nextEl.querySelector("input, textarea, select")
    ) {
      return nextEl;
    }
    if (cb.nextSibling && cb.nextSibling.nodeType === 3) return cb.nextSibling;
    return cb;
  }

  function groupMultiSelectCheckboxes(checkboxes, otherControls) {
    if (checkboxes.length === 0) return [];
    const nameCounts = new Map();
    for (const cb of checkboxes) {
      if (cb.name) nameCounts.set(cb.name, (nameCounts.get(cb.name) || 0) + 1);
    }
    const INDEXED_RE = /^(.+?)([$_:\-]\d+|\[\d+\])$/;
    const QUESTION_SEP_RE = /(\d+[\.、）\)]|[一二三四五六七八九十]+[、\.]|[：:？?])/;

    function isSameGroup(prev, next) {
      if (prev.name && prev.name === next.name) return true;
      if (
        prev.name &&
        next.name &&
        prev.name !== next.name &&
        ((nameCounts.get(prev.name) || 0) > 1 || (nameCounts.get(next.name) || 0) > 1)
      ) {
        return false;
      }
      if (prev.name && next.name) {
        const mPrev = prev.name.match(INDEXED_RE);
        const mNext = next.name.match(INDEXED_RE);
        if (mPrev && mNext && mPrev[1] !== mNext[1]) return false;
      }
      for (const ctrl of otherControls) {
        const afterPrev = prev.compareDocumentPosition(ctrl) & Node.DOCUMENT_POSITION_FOLLOWING;
        const beforeNext = next.compareDocumentPosition(ctrl) & Node.DOCUMENT_POSITION_PRECEDING;
        if (afterPrev && beforeNext) return false;
      }
      try {
        const range = document.createRange();
        range.setStartAfter(getOptionEndNode(prev));
        range.setEndBefore(getOptionStartNode(next));
        const betweenText = cleanText(range.toString());
        if (betweenText && (QUESTION_SEP_RE.test(betweenText) || betweenText.length > 15)) {
          return false;
        }
      } catch {}
      return true;
    }

    const groups = [[checkboxes[0]]];
    for (let i = 1; i < checkboxes.length; i++) {
      if (isSameGroup(checkboxes[i - 1], checkboxes[i])) {
        groups[groups.length - 1].push(checkboxes[i]);
      } else {
        groups.push([checkboxes[i]]);
      }
    }
    return groups;
  }

  function parseControls() {
    const radios = Array.from(document.querySelectorAll('input[type="radio"]')).filter(isChoiceUsable);
    const radioGroups = [];
    const radioMap = new Map();
    for (const r of radios) {
      const key = r.name || `__r_${radioMap.size}`;
      if (!radioMap.has(key)) {
        const arr = [];
        radioMap.set(key, arr);
        radioGroups.push(arr);
      }
      radioMap.get(key).push(r);
    }

    const allCbs = Array.from(document.querySelectorAll('input[type="checkbox"]')).filter(isChoiceUsable);
    const legalCheckboxes = [];
    const questionCbs = [];
    for (const cb of allCbs) {
      if (isLegalCheckbox(cb)) legalCheckboxes.push(cb);
      else questionCbs.push(cb);
    }

    const otherControls = Array.from(
      document.querySelectorAll('input[type="radio"], textarea, select')
    ).filter((el) => !el.disabled);

    const checkboxGroups = groupMultiSelectCheckboxes(questionCbs, otherControls);
    const selects = Array.from(document.querySelectorAll("select")).filter(
      (s) => !s.disabled && isElementVisible(s)
    );
    const textareas = Array.from(document.querySelectorAll("textarea")).filter(
      (t) => !t.disabled && !t.readOnly && isElementVisible(t)
    );
    const textInputs = Array.from(
      document.querySelectorAll('input[type="text"], input[type="number"], input[type="tel"], input:not([type])')
    ).filter((inp) => !inp.disabled && !inp.readOnly && isElementVisible(inp));

    return { radioGroups, checkboxGroups, legalCheckboxes, selects, textareas, textInputs };
  }

  window.__surveyPrefillDefault = ({ radioIndex, commentText }) => {
    const c = parseControls();
    for (const g of c.radioGroups) {
      const target = g[Math.min(radioIndex, g.length - 1)];
      if (target) selectRadio(target);
    }
    for (const g of c.checkboxGroups) {
      const safe = g.filter((cb) => !isExcludedMultiOption(cb));
      const target = safe[0] || g[0];
      if (target) setCheckboxState(target, true);
    }
    for (const sel of c.selects) {
      const valid = Array.from(sel.options).filter(
        (o) => !o.disabled && o.value !== "" && !cleanText(o.text).includes("請選擇")
      );
      if (valid[0]) {
        sel.value = valid[0].value;
        sel.dispatchEvent(new Event("change", { bubbles: true }));
      }
    }
    if (commentText) {
      for (const ta of c.textareas) setNativeValue(ta, commentText);
    }
    for (const cb of c.legalCheckboxes) setCheckboxState(cb, true);
  };

  window.__surveyCaptureTemplate = () => {
    const c = parseControls();
    return {
      radioEntries: c.radioGroups.map((g) => {
        const checked = g.find((r) => r.checked) || null;
        return {
          name: g[0]?.name || "",
          checkedIndex: checked ? g.indexOf(checked) : -1,
          checkedValue: checked ? checked.value : null,
          checkedLabel: checked ? getOptionLabel(checked) : null,
        };
      }),
      checkboxEntries: c.checkboxGroups.map((g) => ({
        name: g[0]?.name || "",
        items: g
          .filter((cb) => cb.checked)
          .map((cb) => ({
            index: g.indexOf(cb),
            value: cb.value,
            label: getOptionLabel(cb),
          })),
      })),
      selectEntries: c.selects.map((sel) => ({
        name: sel.name || "",
        selectedIndex: sel.selectedIndex,
        value: sel.value,
        label: sel.selectedOptions[0] ? cleanText(sel.selectedOptions[0].text) : "",
      })),
      textareaEntries: c.textareas.map((ta) => ({ name: ta.name || "", value: ta.value })),
      textInputEntries: c.textInputs.map((inp) => ({ name: inp.name || "", value: inp.value })),
      legalChecked: c.legalCheckboxes.some((cb) => cb.checked),
    };
  };

  window.__surveyApplyTemplate = (tpl) => {
    const c = parseControls();
    const fallbackRadio = [...tpl.radioEntries].reverse().find((e) => e.checkedIndex >= 0) || null;
    let rCnt = 0, mCnt = 0, sCnt = 0, tCnt = 0;

    c.radioGroups.forEach((g, i) => {
      const gName = g[0]?.name || "";
      const entry =
        (gName && tpl.radioEntries.find((e) => e.name === gName)) ||
        tpl.radioEntries[i] ||
        fallbackRadio;
      if (!entry || entry.checkedIndex < 0) return;
      const target =
        (entry.checkedValue && g.find((r) => r.value === entry.checkedValue)) ||
        (entry.checkedLabel && g.find((r) => getOptionLabel(r) === entry.checkedLabel)) ||
        g[Math.min(entry.checkedIndex, g.length - 1)];
      if (target) {
        selectRadio(target);
        rCnt++;
      }
    });

    const fallbackMulti = [...tpl.checkboxEntries].reverse().find((e) => e.items.length > 0) || null;
    c.checkboxGroups.forEach((g, i) => {
      const gName = g[0]?.name || "";
      const entry =
        (gName && tpl.checkboxEntries.find((e) => e.name === gName)) ||
        tpl.checkboxEntries[i] ||
        fallbackMulti;
      if (!entry) return;
      const selectedSet = new Set();
      for (const item of entry.items) {
        const target =
          (item.value && g.find((cb) => cb.value === item.value)) ||
          (item.label && g.find((cb) => getOptionLabel(cb) === item.label)) ||
          g[Math.min(item.index, g.length - 1)];
        if (target) selectedSet.add(target);
      }
      for (const cb of g) setCheckboxState(cb, selectedSet.has(cb));
      if (selectedSet.size > 0) mCnt++;
    });

    const fallbackSel = [...tpl.selectEntries].reverse().find((e) => e.value !== "") || null;
    c.selects.forEach((sel, i) => {
      const entry =
        (sel.name && tpl.selectEntries.find((e) => e.name === sel.name)) ||
        tpl.selectEntries[i] ||
        fallbackSel;
      if (!entry) return;
      const opts = Array.from(sel.options);
      const targetOpt =
        opts.find((o) => o.value === entry.value) ||
        (entry.label && opts.find((o) => cleanText(o.text) === entry.label)) ||
        opts[Math.min(entry.selectedIndex, opts.length - 1)];
      if (targetOpt) {
        sel.value = targetOpt.value;
        sel.dispatchEvent(new Event("change", { bubbles: true }));
        sCnt++;
      }
    });

    const fallbackTa = [...tpl.textareaEntries].reverse().find((e) => e.value !== "") || null;
    c.textareas.forEach((ta, i) => {
      const entry =
        (ta.name && tpl.textareaEntries.find((e) => e.name === ta.name)) ||
        tpl.textareaEntries[i] ||
        fallbackTa;
      if (entry && entry.value !== "") {
        setNativeValue(ta, entry.value);
        tCnt++;
      }
    });

    c.textInputs.forEach((inp, i) => {
      const entry =
        (inp.name && tpl.textInputEntries.find((e) => e.name === inp.name)) ||
        tpl.textInputEntries[i];
      if (entry && entry.value !== "") {
        setNativeValue(inp, entry.value);
        tCnt++;
      }
    });

    for (const cb of c.legalCheckboxes) setCheckboxState(cb, true);
    return `單${rCnt} 多${mCnt} 選${sCnt} 文${tCnt}`;
  };

  window.__surveyClickSubmit = () => {
    const candidates = Array.from(
      document.querySelectorAll('button, input[type="submit"], input[type="button"], input[type="image"], a')
    ).filter((el) => !el.disabled && isElementVisible(el));
    const ignoreRe = /(取消|返回|回上一頁|重設|清除|關閉|我知道了|教學大綱|中文|English)/i;
    const p1 = /(確認送出|完成送出|送出問卷|確認提交|儲存並送出|提交問卷|填答完成)/;
    const p2 = /(送出|提交|儲存|存檔|完成|確定)/;
    let btn =
      candidates.find((el) => {
        const t = cleanText(el.innerText || el.textContent || el.value);
        return !ignoreRe.test(t) && p1.test(t);
      }) ||
      candidates.find((el) => {
        const t = cleanText(el.innerText || el.textContent || el.value);
        return !ignoreRe.test(t) && p2.test(t);
      }) ||
      candidates.find((el) => el.type === "submit");
    if (btn) {
      btn.click();
      return cleanText(btn.innerText || btn.textContent || btn.value) || "submit";
    }
    const form = document.querySelector("form");
    if (form) {
      form.submit();
      return "form.submit()";
    }
    return null;
  };
})();