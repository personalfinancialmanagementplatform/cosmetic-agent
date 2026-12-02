"""Offline ingredient normalization; explicit input replaces duplicated scripts."""

import argparse
import json
import re
from pathlib import Path


class IngredientParser:
    def __init__(self, json_file_path):
        try:
            with open(json_file_path, "r", encoding="utf-8") as f:
                self.raw_data = json.load(f)

            # 取得原始內容
            raw_content = self.raw_data.get("content_raw", "")

            # --- 終極清洗：移除所有形式的 [more] [less] 以及反斜線轉義 ---
            # 處理包含 \[more\], [more], [LESS] 等各種變體
            self.text = re.sub(
                r"\\?\[more\\?\]|\\?\[less\\?\]", "", raw_content, flags=re.IGNORECASE
            )

            # 取得成分標題
            self.title = self.raw_data.get("title", "unknown_ingredient")
        except (OSError, ValueError, TypeError, AttributeError) as error:
            raise ValueError(
                "Ingredient source must be a readable JSON object"
            ) from error

    def parse_to_master_table(self):
        """主解析邏輯"""
        master_entry = {
            "成分英文名": self.title,
            "成分中文名": "待轉譯 (需串接中文對照表)",
            "INCI 名稱": self._extract(
                r"(?:Chemical/IUPAC Name|Ph. Eur. Name):\s*\*?\*?\s*(.*?)(?:\*\*|\||$)"
            ),
            "正規化名稱": self._extract(r"CAS #:\s*([\d-]+)"),
            "別名": self._extract(r"Also-called-like-this:\s*(.*)"),
            # 抓取成分功能分類標籤
            "成分類型": re.findall(
                r"\[(.*?)\]\(https://incidecoder\.com/ingredient-functions", self.text
            ),
            # 抓取 Quick Facts 點列內容
            "常見功效": self._extract_quick_facts(),
            # 膚質與問題自動標籤化
            "適合哪些膚質或問題": self._infer_skin_type(),
            "不適合哪些膚質或情境": self._extract_caution_context(),
            "常見風險": "請參考 SCCS 報告"
            if "SCCS Opinions" in self.text
            else "未評估",
            "使用注意事項": self._extract(
                r"((?:0\.5-2%|at-home).*?gentle enough for daily use)"
            ),
            "禁忌": self._extract(r"Cosmetic Restrictions:\s*\*?\*?\s*([IVX\d/]+)"),
            "最後核對時間": self.raw_data.get("scraped_at", "N/A"),
        }
        return master_entry

    def _extract(self, pattern):
        """通用單行提取與 Markdown 清理"""
        match = re.search(pattern, self.text)
        if match:
            content = re.sub(r"\*\*+", "", match.group(1)).strip()
            return content
        return ""

    def _extract_quick_facts(self):
        """
        超級強健版：不依賴正則區塊定位，改用逐行掃描旗標。
        """
        lines = self.text.split("\n")
        facts = []
        is_in_quick_facts = False

        # 定義結束抓取的邊界關鍵字（只要行內包含這些字，就停止抓取）
        stop_keywords = [
            "Geeky Details",
            "What else to know",
            "Official CosIng",
            "What-it-does",
        ]

        for line in lines:
            clean_line = line.strip()
            if not clean_line:
                continue

            # 1. 偵測起始點：只要行內有 Quick Facts 就啟動 (不論有沒有 ** 或 #)
            if "Quick Facts" in clean_line:
                is_in_quick_facts = True
                continue  # 跳過標題行

            # 2. 偵測終止點
            if is_in_quick_facts and any(k in clean_line for k in stop_keywords):
                is_in_quick_facts = False
                break

            # 3. 收集內容
            if is_in_quick_facts:
                # 清洗按鈕雜質
                processed = re.sub(
                    r"\\?\[more\\?\]|\\?\[less\\?\]",
                    "",
                    clean_line,
                    flags=re.IGNORECASE,
                )
                # 移除 Markdown 符號與開頭贅字
                processed = re.sub(r"^[*-]\s*", "", processed)
                processed = re.sub(
                    r"^(?:It's |It can |For )", "", processed, flags=re.IGNORECASE
                )

                final_text = processed.strip()
                # 確保不是抓到標題或空內容
                if (
                    final_text
                    and len(final_text) > 5
                    and "Quick Facts" not in final_text
                ):
                    facts.append(final_text)

        return facts

    def _infer_skin_type(self):
        """語義分析標籤"""
        tags = []
        text_lower = self.text.lower()
        mapping = {
            "oily": "油性肌",
            "dry": "乾性肌",
            "sensitive": "敏感肌",
            "blackhead": "黑頭粉刺",
            "acne": "面皰/痘痘",
            "large pores": "毛孔粗大",
            "rosacea": "酒糟/紅黑臉",
        }
        for key, value in mapping.items():
            if key in text_lower:
                tags.append(value)
        return list(set(tags))

    def _extract_caution_context(self):
        """提取使用上的局限性"""
        patterns = [
            r"((?:not|less) effective for .*?\.)",
            r"(only moderately effective for .*?\.)",
        ]
        for p in patterns:
            match = re.search(p, self.text, re.IGNORECASE)
            if match:
                res = match.group(1).strip()
                if "AHA" not in res:  # 排除掉跟果酸比較的干擾句
                    return f"注意：{res}"
        return "尚無明確限制"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Parse an explicitly selected ingredient source JSON."
    )
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parents[3] / "data/processed",
    )
    args = parser.parse_args(argv)
    if not args.input.is_file():
        parser.error("Input JSON does not exist")
    result = IngredientParser(args.input).parse_to_master_table()
    name = (
        re.sub(r"[^a-zA-Z0-9_-]+", "_", str(result["成分英文名"]).lower()).strip("_")
        or args.input.stem
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / (name + "_master.json")
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
