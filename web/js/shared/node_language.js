// ノード上の文（確認文、status）の表示言語。
//
// 言語はウインドウ・Ayaori Profile Managerと同じ決め方: ComfyUIの設定 Ayaori.Language、auto と不正な値は
// Comfy.Locale、合う言語が無ければ英語（ui/window/i18n.js の resolveLanguage）。文を作る時点の設定を読む。
// 値は ComfyUI の app を読める登録のfile（core/profile_selector.js、core/prompt_server.js）が
// setNodeLanguageSource で渡す。このfileと、ここから文を引くfile（selector_node.js、server_actions.js、
// server_overwrite_guard.js）は app をimportしない（Nodeのtestから偽のノードへ当てるため）。
// 受け口が空の時、読めない時は英語。

import { resolveLanguage, translate, LANGUAGE_SETTING_ID } from "../ui/window/i18n.js";

let languageSource = null;

export function setNodeLanguageSource(fn) {
    languageSource = typeof fn === "function" ? fn : null;
}

export function nodeLanguage() {
    try {
        return languageSource ? resolveLanguage({ setting: languageSource() }) : "en";
    } catch (_) {
        return "en";
    }
}

// 辞書から今の言語の文を引く。無い言語・無いkeyは英語（translate と同じ）
export function nodeText(dictionary, key, params = {}) {
    return translate(dictionary, nodeLanguage(), key, params);
}

function settingOf(app, id) {
    try {
        return app?.extensionManager?.setting?.get?.(id) ?? app?.ui?.settings?.getSettingValue?.(id) ?? null;
    } catch (_) {
        return null;
    }
}

// 登録のfileが渡す関数の中身。Ayaori.Language を Comfy.Locale と合わせて言語に直す
export function settingLanguage(app) {
    return resolveLanguage({ setting: settingOf(app, LANGUAGE_SETTING_ID), comfyLocale: settingOf(app, "Comfy.Locale") });
}
