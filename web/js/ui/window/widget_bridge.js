// ウインドウとノードのwidgetの間の読み書き。
//
// 値はwidgetに持つ。ウインドウからの書込みは widget.value の設定、widgetの callback、
// canvasの再描画要求、graphの変更通知をそろえて行う（保存とundoの対象にするため）。
// Vue表示でもwidgetの値は同じ入れ物を通るので、この書き方で両方の表示に反映される。
// ComfyUIのappをimportしない。

export function findWidget(node, widgetName) {
    return ((node && node.widgets) || []).find(widget => widget.name === widgetName) || null;
}

export function writeWidget(node, widgetName, value, graph, canvas) {
    const widget = findWidget(node, widgetName);
    if (!widget) return false;
    widget.value = value;
    widget.callback?.(value, canvas, node);
    node.setDirtyCanvas?.(true, true);
    graph?.change?.();
    return true;
}

// 表示中の欄を、widgetの現在値に合わせる。
// field = {value, original, dirty, externalChange}
//   original: 欄を最後にwidgetへ合わせたときの値
//   dirty: ユーザーが編集中（未反映）
// 編集中の欄は上書きせず、widgetが別の経路で変わったことだけを externalChange で示す。
export function syncField(field, widgetValue) {
    if (!field.dirty) {
        field.value = widgetValue;
        field.original = widgetValue;
        field.externalChange = false;
        return field;
    }
    if (widgetValue !== field.original) field.externalChange = true;
    return field;
}
