// ウインドウ内の表示言語。
//
// 言語はComfyUIの設定画面の「Ayaori」の項目（Ayaori.Language）で
// 決めるようにした。値は auto（ComfyUIに合わせる）、en、ja、zh-CN、zh-TW。auto と不正な値は
// ComfyUIの表示言語（Comfy.Locale）から決め、合う言語が無ければ英語とする。
// ComfyUIのappをimportしない。
// 旧版がブラウザのstorageに保存した言語を設定へ移す処理は削除した。

export const SUPPORTED_LANGUAGES = Object.freeze(["en", "ja", "zh-CN", "zh-TW"]);
export const LANGUAGE_LABELS = Object.freeze({
    "en": "English",
    "ja": "日本語",
    "zh-CN": "简体中文",
    "zh-TW": "繁體中文",
});
export const LANGUAGE_SETTING_ID = "Ayaori.Language";
export const LANGUAGE_SETTING_VALUES = Object.freeze(["auto", ...SUPPORTED_LANGUAGES]);

function isSupported(language) {
    return SUPPORTED_LANGUAGES.includes(language);
}

function fromLocale(locale) {
    if (typeof locale !== "string") return null;
    const value = locale.trim().toLowerCase().replace(/_/g, "-");
    if (!value) return null;
    if (value === "zh-tw" || value === "zh-hk" || value === "zh-mo" || value.startsWith("zh-hant")) {
        return "zh-TW";
    }
    if (value === "zh" || value.startsWith("zh-")) return "zh-CN";
    if (value === "ja" || value.startsWith("ja-")) return "ja";
    if (value === "en" || value.startsWith("en-")) return "en";
    return null;
}

// setting が対応言語ならそれ。auto、無い、不正なら Comfy.Locale から
export function resolveLanguage({ setting, comfyLocale } = {}) {
    if (isSupported(setting)) return setting;
    return fromLocale(comfyLocale) || "en";
}

// 辞書から文言を引く。無い言語は英語、英語にも無ければkeyそのもの。
// 差し込みは元の文の中の {名前} だけを1回で置き換える。差し込んだ値（set名やfile名）に {…} があっても
// 書き換えない（順に置き換えると、先に入れた値の中まで次の置換が当たった）。
// params に無い名前の {…} はそのまま残す
export function translate(dictionary, language, key, params = {}) {
    const table = dictionary[language] || dictionary.en || {};
    const text = table[key] ?? (dictionary.en || {})[key] ?? key;
    return String(text).replace(/\{([A-Za-z0-9_]+)\}/g, (whole, name) =>
        (Object.prototype.hasOwnProperty.call(params, name) ? String(params[name]) : whole));
}
