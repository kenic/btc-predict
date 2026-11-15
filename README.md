# BTC Predictor — 暗号資産の予測比較実験

## English summary

BTC Predictor is a series of cryptocurrency forecasting experiments comparing AI models and statistical methods using technical indicators, market activity and news. It evaluates price direction, volatility and rules for selecting a prediction method or abstaining, with recorded forecasts checked against subsequent market prices.

The current focus, **Phase 8d**, uses newly received news and technical indicators to forecast BTC-USD and XRP-USD direction four hours after news receipt. It compares **GPT-6 Astra, Claude Fable, Jev and Kairos General**, with an additional **Kairos News** arm that groups seven return-range probabilities into up, flat and down and abstains when flat is largest or the leading groups tie. This additional arm uses the same Kairos model with a different question format, not a dedicated news model.

Direction accuracy and paper-trading performance are reported separately. Phase 8d simulates a fixed **USD 1,000 per trade**, without compounding, using entry prices after each model responds and a shared four-hour exit, including spread, fees and slippage. **No real orders or fund transfers are made.** Inputs are restricted to information available at prediction time; late or failed forecasts remain recorded rather than being replayed. Results from experiments with different inputs, periods or trading rules are kept separate.

Explore the [live experiment](https://btc.kenic.jp/) and [Phase 8d dashboard](https://btc.kenic.jp/phase8d/). Detailed design and operational notes are linked below.

## 日本語概要

テクニカル指標・売買情報・ニュースから暗号資産の値動きを予測し、保存した予測を実際の価格と照合する実験です。方向予測、ボラティリティ予測、予測方法の使い分けを段階的に検証しています。

**実際の注文や資金移動は行いません。** ペーパートレードの成績は、予測の的中率と分けて集計します。過去の実験とは入力・対象期間・売買条件が異なるため、成績をそのまま混ぜて比較しません。

- [実験サイト](https://btc.kenic.jp/)
- [Phase 8d：新着ニュースによる予測・評価](https://btc.kenic.jp/phase8d/)
- [ニュース収集状況と取得履歴](https://btc.kenic.jp/phase8pre/)
- [Phase 7：予測方法の使い分け](https://btc.kenic.jp/phase7/)

## 現在の中心：Phase 8d

BTC-USD・XRP-USDに関連する新しいニュースを受信したら、その時点までに取得したニュースとテクニカル指標を使い、**受信から4時間後の方向**を予測します。毎時の定時予測ではなく、新着ニュースが起点です。板情報・売買フローは8dの入力に含みません。

| 比較方式 | 出力と判断 |
|---|---|
| GPT-6 Astra | 上昇確率55%以上で上昇、45%以下で下落、その間は見送り |
| Claude Fable | 同上 |
| Jev | 同上 |
| Kairos General | 同上。`DMIND/Kairos` の `general` を使用 |
| Kairos News（追加比較） | 7つの値動き区分を予測。上昇3区分・下落3区分の確率を合計し、横ばいが最大または同率なら見送り |

### Kairos Newsの追加比較

2026年11月15日に追加した、**同じKairosへ7区分で質問する別の比較枠**です。現行の[公式ニュース予測仕様](https://dmind.ai/docs/kairos/api-reference/news)に沿った通常のAPI呼び出しであり、専用モデルや `news_return` プロファイルを使用するものではありません。

- 元の8dで保存したニュース・指標をそのまま使い、追加で1回呼び出します。
- 「ほぼ横ばい」は **−0.15%超〜＋0.15%未満**。7区分の確率を上昇・横ばい・下落へまとめて判断します。
- 元の4方式とは別のデータベース・サービスに記録します。追加前のニュースは再予測しません。
- 画面の追加比較欄は、5方式で入力・評価価格が一致するイベントを対象にします。
- 上昇側3区分の確率は「少しでも上がる確率」ではないため、元の二値Brier・LogLossには混ぜません。

詳しい区分、追加呼び出しの上限、保存・評価の仕様は [PHASE8D-NEWS.md](PHASE8D-NEWS.md) を参照してください。

### ペーパートレードの条件

**各方式、1取引につき1,000 USD固定・複利なし**です。ニュース受信時の参考価格による方向評価と、AIの回答後に取引を始める仮想損益を分けます。

- 入口：各AIが回答を完了した後に取得した売買価格。
- 出口：全方式共通の「ニュース受信から4時間後」。
- コスト：実測スプレッドに加え、片道手数料5 bps・片道スリッページ5 bps。
- 売りは仮想ショート。借入費用・資金調達費用・実際の注文数量に対する約定はモデル化しません。
- API費用は売買損益に含みません。イベント別合計と、重複保有を避けた成績を別表示します。

### 時刻と失敗の扱い

予測開始は受信後60秒以内、回答完了は120秒以内です。予測時点に未取得だった記事の修正・価格・指標を過去の入力に混入させません。期限超過、入力不足、API失敗は記録に残し、後から再実行して成功データに置き換えません。

詳細：[Phase 8dの設計・運用](PHASE8D.md)、[価格・指標アーカイブ Phase 8pre2](PHASE8PRE2.md)。

## 最近の運用修正

- **SQLite補助ファイルのアクセス修正**：価格DBを読み取る際のWAL補助ファイル利用をサービス設定で許可。アプリの価格DB接続は読み取り専用を維持しています。
- **ニュース入力作成の遅延修正**：不要なRSS本文を履歴集計で読み込まないようにし、取得履歴と集計用の索引を追加しました。同一時刻の入力が修正前後で完全一致することを検証済みです。測定時のニュース入力作成は約160秒から約0.15秒、指標・価格を含む全入力準備は本番サービス内で約2.7秒でした。
- 修正前のコード・データと変更履歴を保存し、予測条件・60秒の期限・過去の失敗記録は維持しています。修正後の継続的な本番成功件数はダッシュボードで確認してください。

索引定義と監査付きの修正適用処理は [`deploy/maintenance/`](deploy/maintenance/) にあります。適用処理は特定の修正前状態を検証する一度限りの運用用で、一般的な初期セットアップ用ではありません。

## これまでの実験

| 段階 | 主な検証内容 | 詳細 |
|---|---|---|
| Phase 1–3 | GPT・Jevによる次の1時間の方向予測 | [過去の方向予測画面](https://btc.kenic.jp/direction/) |
| Phase 4 | 次の1時間のボラティリティをQUIET／NORMAL／ACTIVEに分類 | [PHASE4.md](PHASE4.md) |
| Phase 4R・5 | 繰り返し判定、ボラティリティの数値予測 | [NEXT_STAGES.md](NEXT_STAGES.md)、[PHASE5B.md](PHASE5B.md)、[PHASE5C.md](PHASE5C.md) |
| Phase 6系 | 高ボラティリティと予測した時間帯の方向予測、追加観測・モデル比較 | [PHASE6.md](PHASE6.md)、[PHASE6B.md](PHASE6B.md)、[PHASE6C.md](PHASE6C.md)、[PHASE6D.md](PHASE6D.md) |
| Phase 7 | 相場の状態に応じて予測方法・見送りを選ぶ固定ルールの60日間検証 | [PHASE7.md](PHASE7.md) |
| Phase 8pre | ニュース取得時刻・記事の版・取得状況を保存 | [PHASE8PRE.md](PHASE8PRE.md)、[NEWS_DASHBOARD.md](NEWS_DASHBOARD.md) |
| Phase 8a | 同じニュースを4方式へ渡す、5銘柄の4時間予測 | [PHASE8A.md](PHASE8A.md)、[毎時運用](PHASE8A-HOURLY.md)、[画面](PHASE8A-WEB.md) |
| Phase 8b | 8aと同じニュースにテクニカル指標を追加 | [PHASE8B.md](PHASE8B.md) |
| Phase 8c | 複数時間足・板情報・売買フローも加えて比較 | [PHASE8C.md](PHASE8C.md) |
| Phase 8d | BTC・XRPの新着ニュースを起点とする予測とコスト込み評価 | [PHASE8D.md](PHASE8D.md)、[Kairos News追加比較](PHASE8D-NEWS.md) |

補足：[5分足アーカイブ](CANDLE_COLLECTOR.md)、[ニュース収集の継続性](NEWS_CONTINUITY.md)、[8aの5銘柄試験](PHASE8A-MULTIASSET.md)。旧実験の履歴や評価は別に保持しています。旧画面の「初期資金1万円」のシミュレーションと、8dの「1取引1,000ドル」は異なる設定です。

## 開発・検証

各実験の起動・配備は対応する設計文書を参照してください。認証情報はサーバー側の環境設定で管理し、リポジトリへ保存しません。観測用DBや実APIの応答もコミット対象外です。

今回のニュース処理とKairos Newsのテスト：

```sh
python3 -m unittest tests_news.test_news tests_phase8d_news.test_news -q
```

元の8dの統合テスト（依存パッケージを用意した環境）：

```sh
python3 -m unittest tests_phase8d.test_phase8d -q
```

テストは一時データと模擬応答を使います。接続確認の実API呼び出しは別手順で、本番成績に混ぜません。
