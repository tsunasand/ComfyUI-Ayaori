// ウインドウの入力欄の、使う人が手で変えた高さ。
//
// ウインドウの種類と欄ごとにブラウザのstorageへ保存する（ノードごとには覚えない。workflowへは保存しない）。
// storageは使えないことがあるので、読み書きの例外は握りつぶす。値はCSSのpx（ウインドウの倍率を掛ける前）。
// ComfyUIのappをimportしない。

export const TEXT_HEIGHT_STORAGE_KEY = "Ayaori.window.textHeights";

function storage() {
    try {
        return window.localStorage;
    } catch (_) {
        return null;
    }
}

function readAll() {
    try {
        const raw = storage()?.getItem(TEXT_HEIGHT_STORAGE_KEY);
        if (!raw) return {};
        const data = JSON.parse(raw);
        return data && typeof data === "object" && !Array.isArray(data) ? data : {};
    } catch (_) {
        return {};
    }
}

const keyOf = (windowType, field) => `${windowType}/${field}`;
const valid = value => typeof value === "number" && Number.isFinite(value) && value > 0;

export function getTextHeight(windowType, field) {
    const value = readAll()[keyOf(windowType, field)];
    return valid(value) ? value : null;
}

export function setTextHeight(windowType, field, px) {
    if (!valid(px)) return false;
    try {
        const store = storage();
        if (!store) return false;
        const data = readAll();
        data[keyOf(windowType, field)] = px;
        store.setItem(TEXT_HEIGHT_STORAGE_KEY, JSON.stringify(data));
        return true;
    } catch (_) {
        return false;
    }
}
