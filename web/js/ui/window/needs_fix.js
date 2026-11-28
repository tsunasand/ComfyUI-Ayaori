// 直す欄の表示。ウインドウの欄に「直す必要がある」印を
// 付け外しする共通部品。
//
// backendは文と別に直す欄の名前の一覧を返し、呼び出し側はその一覧の欄にだけ印を付ける（文から欄を推測しない。
// 訳すと壊れるため）。正しい値かは調べず、欄の値を変えた時に呼び出し側が外す。
//
// 印は2つ: 入力の要素の class "ayaori-needs-fix"（枠をComfyUIの配色のエラー用の色 --error-text で描く）と、欄の名前の
// 要素の中の印（data-ayaori="needs_fix_mark"、title に理由）。色だけに頼らないよう、名前の横に記号と理由を添える。
// 入力の要素の style には色を書かない（設定不可の灰色は標準の disabled のままにするため）。
// canvas上のwidgetは対象外。Selectorのウインドウの「サンプリングの方式」の区画で使う。

const STYLE_ID = "ayaori-needs-fix-style";
export const NEEDS_FIX_CLASS = "ayaori-needs-fix";
const MARK_NAME = "needs_fix_mark";
const MARK_TEXT = "⚠";

const STYLE = `
.ayaori-needs-fix { outline: 2px solid var(--error-text, #ff4444); outline-offset: 1px; }
.ayaori-needs-fix-mark { color: var(--error-text, #ff4444); margin-left: 4px; cursor: help; }
`;

function ensureStyle(doc) {
    if (!doc || typeof doc.getElementById !== "function" || doc.getElementById(STYLE_ID)) return;
    const style = doc.createElement("style");
    style.id = STYLE_ID;
    style.textContent = STYLE;
    doc.head?.appendChild(style);
}

function hasClass(element, name) {
    return String(element?.className || "").split(/\s+/).includes(name);
}

function setClass(element, name, on) {
    if (!element || hasClass(element, name) === on) return;
    const names = String(element.className || "").split(/\s+/).filter(n => n && n !== name);
    if (on) names.push(name);
    element.className = names.join(" ");
}

function findMark(label) {
    // 実物のDOMの children は HTMLCollection（配列の関数を持たない）なので配列へ直してから探す
    return Array.from(label?.children || []).find(child => child.getAttribute?.("data-ayaori") === MARK_NAME) || null;
}

// input: 欄の入力の要素。label: 欄の名前の要素（印はこの中に置く）。on: 印を付けるか。reason: hoverで出す理由
export function setNeedsFix(doc, input, label, on, reason = "") {
    ensureStyle(doc);
    setClass(input, NEEDS_FIX_CLASS, Boolean(on));
    if (!label) return;
    let mark = findMark(label);
    if (on) {
        if (!mark) {
            mark = doc.createElement("span");
            mark.className = "ayaori-needs-fix-mark";
            mark.setAttribute("data-ayaori", MARK_NAME);
            mark.textContent = MARK_TEXT;
            label.appendChild(mark);
        }
        mark.hidden = false;
        if (mark.style) mark.style.display = "";
        mark.title = String(reason || "");
    } else if (mark) {
        mark.hidden = true;
        if (mark.style) mark.style.display = "none";
    }
}
