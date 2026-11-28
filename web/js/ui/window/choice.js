// ウインドウ内に出す選択肢の確認。
//
// ブラウザの confirm は2択しか出せないため、3択以上はこの部品で出す。初期の選択（Enter と Escape で決まるもの）を
// 指定でき、使う人が間違えて押してもやり直せるもの（キャンセル）にする。DOMはui/windowの部品で組み立て、
// 文字列は textContent で入れる。ComfyUIのappをimportしない。
//
// 確認はウインドウ全体に重ね、後ろを薄暗くして中央に出す（ウインドウの一番下に足すと
// スクロールの外に出て見えず、答え待ちのまま固まった）。cancel() で初期の選択として終わらせられる
// （確認を出したままウインドウが描き直された時のため）。

import { el } from "./dom.js";

const STYLE_ID = "ayaori-window-choice-style";
const STYLE = `
.ayaori-window-choice-backdrop { position: absolute; inset: 0; z-index: 20; display: flex; align-items: center;
  justify-content: center; background: rgba(0,0,0,.55); }
.ayaori-window-choice { max-width: 80%; padding: 12px 14px; border: 1px solid #FF9800; border-radius: 6px;
  background: var(--comfy-menu-bg, #2b2b2b); box-shadow: 0 6px 24px rgba(0,0,0,.6); }
.ayaori-window-choice-question { white-space: pre-wrap; }
.ayaori-window-choice-buttons { display: flex; gap: 6px; margin-top: 10px; }
`;

function ensureStyle(doc) {
    if (doc.getElementById?.(STYLE_ID)) return;
    const style = doc.createElement("style");
    style.id = STYLE_ID;
    style.textContent = STYLE;
    doc.head?.appendChild(style);
}

// ウインドウの外枠（class "ayaori-window"）。見つからなければ host の親
function overlayHost(host) {
    for (let node = host; node; node = node.parentNode) {
        if (String(node.className || "").split(/\s+/).includes("ayaori-window")) return node;
    }
    return host.parentNode || host;
}

// host を含むウインドウに確認を重ね、押された選択肢の key を返す。marker は data-ayaori の値（testと実機で探すため）。
// 戻り値の promise には cancel()（初期の選択で終わらせる）が付く
export function askChoice(doc, host, { marker, question, choices, defaultKey }) {
    ensureStyle(doc);
    let finish;
    const promise = new Promise((resolve) => {
        const backdrop = el(doc, "div", { className: "ayaori-window-choice-backdrop" });
        const box = el(doc, "div", { className: "ayaori-window-choice" });
        box.setAttribute("data-ayaori", marker);
        box.setAttribute("data-default", defaultKey);
        box.setAttribute("tabindex", "-1");
        let done = false;
        finish = (key) => {
            if (done) return;
            done = true;
            backdrop.remove();
            resolve(key);
        };
        box.appendChild(el(doc, "div", { className: "ayaori-window-choice-question", text: question }));
        const row = el(doc, "div", { className: "ayaori-window-choice-buttons" });
        let defaultButton = null;
        for (const choice of choices) {
            const button = el(doc, "button", { text: choice.label });
            button.setAttribute("data-choice", choice.key);
            if (choice.apart) button.style.marginLeft = "auto";
            button.addEventListener("click", () => finish(choice.key));
            if (choice.key === defaultKey) defaultButton = button;
            row.appendChild(button);
        }
        box.appendChild(row);
        box.addEventListener("keydown", (event) => {
            // Enter で押されたボタン（Tabで選んだもの）はそのボタンの動きに任せる
            const onButton = event.target && event.target !== box && event.target.tagName === "BUTTON";
            if (event.key === "Escape" || (event.key === "Enter" && !onButton)) {
                event.preventDefault?.();
                event.stopPropagation?.();
                finish(defaultKey);
            }
        });
        backdrop.appendChild(box);
        overlayHost(host).appendChild(backdrop);
        defaultButton?.focus?.();
    });
    promise.cancel = () => finish(defaultKey);
    return promise;
}
