# kekkyoku-docchi

A/B 形式の Battle にユーザーが投票する Web アプリケーション。  
Recommend API / Daily Limit / Premium Analytics を備えた Django + DRF プロジェクト。

---

## 🚀 概要

**kekkyoku-docchi** は、  
2つの選択肢（A / B）から「どっち？」を投票する A/B Battle アプリです。

本リポジトリは **Backend（Django + DRF）** を中心に構成されており、  
Recommend API を安全・高性能に運用するための **構造的な再発防止設計**が特徴です。

---

## ✨ 主な機能

### 🔁 Recommend API
- 未投票 Battle を **ランダムに1件**返却
- **DB レベルのランダム (`order_by("?")`) は使用禁止**
- 抽出ロジックは `battles/recommendation.py` に完全分離

### ⏰ Daily Limit
- **1日あたり投票上限あり**
- **JST 04:00 切り替え**
- 境界は `[start, end)`（04:00 ちょうどは新しい日）

### 🗳 投票制約
- **1ユーザー × 1 Battle × 1票**
- DB 制約：`UniqueConstraint(battle, user)`

### 📊 Analytics（Premium）
- 勝率・理由タグ集計
- A/B バイアス分析
- Premium ユーザー限定 API

---

## 🧱 技術スタック

- Backend：Django / Django REST Framework
- Auth：Custom User（`battles.User`）
- DB：SQLite（開発）
- Test：pytest / pytest-django / freezegun
- CI：GitHub Actions
- Python：3.12

---

## 📂 ディレクトリ構成（抜粋）

