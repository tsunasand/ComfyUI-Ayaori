// ComfyUIの設定画面の「Ayaori」の項目。
//
// 言語の設定を足し、変えると開いているすべてのウインドウを描き直す。
// 旧版がブラウザのstorageに保存した言語を設定へ移す処理は削除した。

import { app } from "../../../../scripts/app.js";
import { LANGUAGE_SETTING_ID, LANGUAGE_SETTING_VALUES, LANGUAGE_LABELS, resolveLanguage } from "../ui/window/i18n.js";
import { setLanguageSource, refreshWindowLanguage } from "../ui/window/panel.js";

function settingStore() {
    return app.extensionManager?.setting || null;
}

function readSetting() {
    try {
        return settingStore()?.get?.(LANGUAGE_SETTING_ID)
            ?? app.ui?.settings?.getSettingValue?.(LANGUAGE_SETTING_ID);
    } catch (_) {
        return undefined;
    }
}

// ComfyUIの言語が変わっても、Ayaoriで表示する言語（固定の言語、または auto で同じ言語に
// 当たる時）が変わらなければ描き直さない。描き直すと、開いている入力画面の入力が消えるため。
// 前後の値が届かない時は、言語が変わったものとして描き直す（枠だけ古い言語で残るほうを避ける）
export function localeChangeMovesLanguage(setting, detail) {
    if (!detail || typeof detail !== "object" || !("value" in detail)) return true;
    return resolveLanguage({ setting, comfyLocale: detail.oldValue })
        !== resolveLanguage({ setting, comfyLocale: detail.value });
}

app.registerExtension({
    name: "Ayaori.Settings",
    settings: [
        {
            id: LANGUAGE_SETTING_ID,
            category: ["Ayaori", "Window", "Language"],
            name: "Window language",
            tooltip: "Language of the Ayaori windows and of the common error messages. "
                + "Auto follows the ComfyUI language.",
            type: "combo",
            defaultValue: "auto",
            options: LANGUAGE_SETTING_VALUES.map(value => ({
                value, text: value === "auto" ? "Auto (ComfyUI language)" : LANGUAGE_LABELS[value],
            })),
            onChange: () => refreshWindowLanguage(),
        },
    ],
    setup() {
        setLanguageSource(readSetting);
        // `auto` はComfyUIの言語に合わせるので、ComfyUIの言語が変わった時も開いているウインドウを描き直す
        // （本文は描き直しの度に今の言語を読むが、枠の見出しやボタンはこの描き直しが無いと前の言語のまま残る）。
        // 設定画面からの変更でもプログラムからの変更でも `<設定ID>.change` が届く（frontend 1.58で確認）
        app.ui?.settings?.addEventListener?.("Comfy.Locale.change", event => {
            if (localeChangeMovesLanguage(readSetting(), event?.detail)) refreshWindowLanguage();
        });
    },
});
