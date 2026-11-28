<!--このDocumentはAIエージェントによる編集を禁止する -->
<!-- markdownlint-disable -->

<h1 style="border:none;">
<img src="./images/title.png" style="max-width:100%" alt="">
</h1>

<h1>
ComfyUI_SmartProfileManager</h1>
<h3>
Smart Profile Manager Custmnode Suite</h3>

This is a ComfyUI custom node suite that includes a main node for centrally managing recommended settings for each checkpoint (steps, cfg, sampler, scheduler, resolution, and quality tags) via JSON profiles and automatically applying them during workflow execution, along with a set of useful auxiliary features.

チェックポイントごとの推奨設定（steps, cfg, sampler, scheduler, 画像サイズ, 品質タグ 等）を、それぞれ個別のプロファイルに記録しワークフロー実行時に自動適用するメインノードと、それを補助する便利機能を備えた ComfyUI のカスタムノードスイートです。

## Features / 特徴

- **モデル別プロファイル自動適用**: モデル選択時にモデルフォルダー内の `[ModelName]_SPsettings.json` サイドカーファイルを検索、ファイルが存在しない場合 `presets.json` の正規表現マッチングにより設定を自動読み込み。
- **SMART_PIPE パイプライン**: 全設定を `SMART_PIPE` で一括伝搬、下流ノードで個別展開が可能。`Smart Pipe Combiner` を使用して `[Any]Pipe` を `SMART_PIPE` へ同梱し、任意の位置で `Smart Pipe Hub` により展開が可能。
- **リアルタイムプレビュー**: Editor でモデルを変更すると Router などの表示が即座に更新（Run 不要）
- **モデルサンプリング自動判別**: SD1.5/SDXL/SD3/AuraFlow/Flux を自動検出し適切な sampling を適用。

## Nodes Overview / ノードの概要

<!--以下のLink先Documentはエージェントによる追記や修正を許可する -->

<p>
<img align="middle" width="80" src="./images/character3.png" alt="">
&emsp;
<a style="font-size:25px;" href="docs/overview_en.md">English</a>
<span style="font-size:20px;"> | </span>
<a style="font-size:25px;" href="docs/overview_ja.md">日本語</a>
</p>

## Nodes Manual / ノードマニュアル

<!--以下のLink先DocumentはAI現時点で編集不要、将来整備予定 -->

<p>
<img align="middle" width="80" src="./images/character2.png" alt="">
&emsp;
<a style="font-size:25px;" href="docs/nodes_manual_en.md">English</a>
<span style="font-size:20px;"> | </span>
<a style="font-size:25px;" href="docs/nodes_manual_ja.md">日本語</a>
</p>
