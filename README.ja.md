<!-- markdownlint-disable -->

<p align="center">
<img src="./images/title.png" width="100%" alt="Ayaori">
</p>

<p align="center"><a href="README.md">English</a> | 日本語</p>

# ComfyUI-Ayaori

モデルごとの設定（読込、sampling、model sampling、画像サイズ、quality tag、LoRA）を、モデルと同じフォルダのプロファイルに保存しておく ComfyUI のカスタムノード集です。モデルを選ぶとプロファイルを読み込み、その設定をワイヤで接続した各ノードへ渡します。プロンプトの保存と、名前付きのセクションに分けて使い回すことも出来ます。

## 特徴

- **モデル別のプロファイル**: モデルを選ぶと、モデルと同じフォルダに保存したプロファイル（`<モデル名>_ayaprofile.json`）を読み込みます。プロファイルの無いモデルは、選んでいるプリセット集の中から、モデル名に当てはまる最初のプリセットを読み込みます。
- **プロンプトの管理**: プロンプトをフォルダとサムネイル付きで保存し、ウインドウの一覧から選んで読み込みます。保存したプロンプトからランダムに選ぶことも出来ます。
- **セクション構文**: プロンプト全体を `[section]:` 〜 `[/]` で囲み、その中に `[background]:` 〜 `[/]` のようにセクションを分けて書いてください。セクション名は Ayaori Prompt Server の Help の一覧から選んでください。detailer などへは、Ayaori Prompt Extractor で必要なセクションだけを渡すことが出来ます。
- **設定とプロンプトをまとめて渡す**: Ayaori Control Center は、設定を `ayaori_pipe` に、プロンプトを `prompt_pipe` にまとめて出力します。値は、任意の位置で Receiver ノードを接続して取り出すことが出来ます。
- **LoRA もプロファイルに**: モデルごとにほぼ固定で使う LoRA と trigger word をプロファイルに書いておけば、入れ忘れがありません。プロファイルと Ayaori Prompt Server に書いた LoRA は Ayaori LoRA Loader で適用し、プロファイルの trigger word は Ayaori Control Center で ON・OFF を切り替えることが出来ます。
- **画像の保存**: Ayaori Image Saver は、日付・モデル名・seed などを使って、保存名の書式を書くことが出来ます。png のメタデータは、全て使用する（ComfyUI の workflow と prompt、A1111 形式の `parameters`）か、使用しないかを選ぶことが出来ます。

## 動作環境

- ComfyUI 0.48.0 で動作確認済みです。
- ComfyUI の画面は **canvas** 表示で動作確認済みです。Vue 表示（Nodes 2.0）は動作保証の対象外です。
- 追加の Python パッケージは必要有りません。gguf のモデルを読む時は、gguf に対応した別のカスタムノードが必要です。
- ComfyUI を `--multi-user` で起動している時は、プロファイルとプリセットの編集と、Ayaori Prompt Server のランダムな選択は出来ません。

## インストール

ComfyUI の `custom_nodes` フォルダで、git clone します（git が必要です）。

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/tsunasand/ComfyUI-Ayaori.git
```

インストール後に ComfyUI を再起動してください。

## 使い始め

サンプルのワークフローが同梱されています。ComfyUI のテンプレートの一覧（Templates）から、ComfyUI-Ayaori の **Ayaori_workflow_example1** を開いてください。ワークフローの中のノート（Markdown Note）に、使う前に選び直すファイルと、必要な追加のカスタムノードを書いてあります。

自分でプロファイルを作る時の最小の手順:

1. **Ayaori Profile Selector** を置き、`ckpt_name` でモデルを選んでください。
2. **Open Profile Window** でウインドウを開き、`model_family` を選んでください。
3. ファイルに VAE や text encoder が入っていないモデル（diffusion model だけのファイルなど）は、読込の欄で text encoder、`text_encoder_type`、VAE を選んでください。
4. **Save** を押してください。以後、このモデルを選ぶと、保存した設定が読み込まれます。

詳しい説明は、Ayaori Profile Selector・Ayaori Prompt Server・Ayaori Image Saver の **Help** を確認してください。Ayaori Profile Selector のウインドウでは、項目名にマウスを載せると、簡単な説明が表示されます。

## ノード

| カテゴリ | ノード | 概要 |
|---|---|---|
| Profile | Ayaori Profile Selector | モデルを選び、プロファイルを編集・保存する。プロファイルの設定を下流へ渡す |
| Profile | Ayaori Control Center | プロファイルの設定とプロンプトを受け取り、quality tag と trigger word を合わせて、設定を `ayaori_pipe` に、プロンプトを `prompt_pipe` にまとめて出力する。trigger word の ON・OFF と、ノードの接続図（Connections）の表示 |
| Loader | Ayaori Universal Loader | プロファイルの読込の設定どおりにモデル・text encoder・VAE を読み込み、model sampling の設定を適用する |
| Loader | Ayaori LoRA Loader | プロファイルと Ayaori Prompt Server に書いた LoRA を適用する |
| Prompt | Ayaori Prompt Server | プロンプトの保存・読込、セクション構文、ランダムな選択 |
| Prompt | Ayaori Prompt Receiver | Ayaori Control Center が組み立てた positive と negative のプロンプトを取り出す |
| Prompt | Ayaori Prompt Extractor | セクションを名前で選んで取り出す（detailer 用など） |
| Pipe | Ayaori Settings Receiver | `ayaori_pipe` から、選んだ項目（steps、cfg、sampler など）を取り出す |
| Image | Ayaori Size Selector | 画像サイズとバッチ数を選び、latent を作る。候補はプロファイルの画像サイズ（ノードで別のサイズも選択出来る） |
| Image | Ayaori Scale Calc | 拡大・縮小の後の解像度やタイルの大きさを計算する |
| Image | Ayaori Image Saver | 画像を保存する。保存名の書式を書くことが出来、メタデータを使用するかどうかを選択出来る |
| Utility | Ayaori Multi Seed | 1つの seed から、足す・引く・そのままを選んで3つの seed を作る |
| Utility | Ayaori Text | コメント（`//`、`/* */`）を書くことが出来るテキスト。出力時に、コメントと、重複した `,`・`\|`・改行・空白を取り除く |
| Utility | Ayaori Text Concat | 3つまでのテキストを `,` でつなぎ、重複した `,`・`\|`・改行・空白を取り除く |
| Utility | Ayaori List | `---` で区切り、`番号:` を頭に付けた項目のリストを書く |
| Utility | Ayaori List Extractor | リストから、番号を指定するか、ランダムに1件を取り出す。Ayaori Prompt Server へ渡す出力もある |
| Utility | Ayaori Show Anything | 値を画面に表示し、そのまま下流へ流す |
| Conditional | Ayaori If Value | Boolean に応じて、2つの数のどちらかを INT・FLOAT・STRING で出力する |
| Conditional | Ayaori Compare Value | 値を数と比べて（`==`、`>` など）Boolean を出力する |
| Routing | Ayaori Lazy Switch 4 / 3x3 / 2x3 | 使わない側を実行せずに、入力を切り替える |
| Routing | Ayaori Wire Breaker | ワイヤの途中に挟み、Stop の時は、先のノードを実行しないか（Stop Downstream）、その値を渡さずに実行するか（Stop Output Value）を選択出来る。ウィジェットの無い必須の入力には、Stop Output Value でも元の値が渡る |

## 保存場所

| 何 | 場所 |
|---|---|
| プロファイル | モデルと同じフォルダの `<モデル名>_ayaprofile.json` |
| プロンプト | `ComfyUI/user/<ユーザー名>/ComfyUI_Ayaori/prompts/`（通常は `default`） |
| プリセット・サイズのプリセットなど | `ComfyUI/user/default/ComfyUI_Ayaori/` |

## 注意

- Vue 表示（Nodes 2.0）は動作保証の対象外です。canvas と Vue を切り替えた直後に表示が崩れた時は、F5 で直ります。
- Ayaori はノードの大きさを自動で変えません。中身が収まらない時は、ノードを広げてください。

## Help

ノードの Help ボタンと同じ内容です。

- [Ayaori Profile Selector](guides/selector_help.md#日本語)
- [Ayaori Prompt Server](guides/server_help.md#日本語)
- [Ayaori Image Saver](guides/saver_help.md#日本語)

## ライセンス

[MIT](LICENSE)
