import streamlit as st
import fitz  # PyMuPDF
import io
import zipfile
import re

# 設定網頁標題與外觀
st.set_page_config(
    page_title="出口報單金額遮蔽工具(報單號碼命名版)",
    page_icon="📄",
    layout="centered"
)

# 網頁主標題與介紹
st.title("📄 出口報單 - 金額與單價自動遮蔽工具 (報單號碼命名版)")
st.markdown("""
這個工具可以協助你**同時批次處理多個檔案**，一秒塗白出口報單中的「離岸價格」、「單價與金額」以及相關總額欄位。
此外，系統會**自動偵測報單第一頁的「報單號碼(3)」，並智慧轉換為「條碼文字內容」作為新檔案的名稱**，100% 完美保留原始表格排版。
""")

# 側邊欄微調設定（讓使用者不需要改程式碼就能微調遮蓋位置）
st.sidebar.header("🛠️ 遮罩座標微調設定")
st.sidebar.markdown("如果發現金額沒蓋準，或遮到其他欄位，請微調下方比例（會同時應用到所有上傳的檔案）：")

# 1. 明細表格：離岸價格欄位微調
st.sidebar.subheader("1. 離岸價格欄位 (每一頁)")
col_left = st.sidebar.slider("離岸價格左邊界 (比例)", 0.50, 0.95, 0.80, 0.01)
col_right = st.sidebar.slider("離岸價格右邊界 (比例)", 0.60, 0.99, 0.91, 0.01)
col_top = st.sidebar.slider("離岸價格上邊界 (比例)", 0.05, 0.40, 0.15, 0.01)
col_bottom = st.sidebar.slider("離岸價格下邊界 (比例)", 0.70, 0.98, 0.90, 0.01)

# 2. 明細表格：單價與金額欄位微調
st.sidebar.subheader("2. 單價與金額欄位 (每一頁)")
col_price_left = st.sidebar.slider("單價欄位左邊界 (比例)", 0.40, 0.80, 0.53, 0.01)
col_price_right = st.sidebar.slider("單價欄位右邊界 (比例)", 0.50, 0.90, 0.70, 0.01)
col_price_top = st.sidebar.slider("單價欄位上邊界 (比例)", 0.05, 0.40, 0.15, 0.01)
col_price_bottom = st.sidebar.slider("單價欄位下邊界 (比例)", 0.70, 0.98, 0.90, 0.01)

# 3. 第一頁專有金額微調
st.sidebar.subheader("3. 第一頁專有總額欄位")
inv_top = st.sidebar.slider("第一頁右上發票總額上邊界", 0.05, 0.20, 0.12, 0.01)
inv_bottom = st.sidebar.slider("第一頁右上發票總額下邊界", 0.15, 0.30, 0.23, 0.01)
fob_top = st.sidebar.slider("第一頁右下總離岸價格上邊界", 0.35, 0.55, 0.45, 0.01)
fob_bottom = st.sidebar.slider("第一頁右下總離岸價格下邊界", 0.45, 0.65, 0.52, 0.01)


def extract_declaration_barcode_no(page):
    """
    從報單第一頁提取「報單號碼(3)」，並將其轉化為條碼文字格式。
    不使用「海關通關號碼(4)」欄位，純靠報單號碼轉換。
    使用超強健的「無空白特徵匹配法」，徹底解決因 PDF 換行、排版或間距造成的辨識失敗問題。
    
    轉換規則：
    - 若含有「//」，則轉為一個空格，其餘單斜線直接移除。例如：DA//15/164/X1203 -> DA 15164X1203
    - 若僅含有單斜線「/」，則所有斜線均轉為空格。例如：AT/BC/15/112/F2521 -> AT BC 15 112 F2521
    """
    text = page.get_text("text")
    
    # 1. 將所有空白字元（空格、換行、定位鍵等）完全移除，合併成單一字串
    stripped_text = "".join(text.split())
    
    # 2. 定義台灣海關報單號碼格式的正則表達式
    # 格式一（雙斜線）：兩個英文字母 + // + 兩位英數 + / + 三位英數 + / + 五位英數，例如 DA//15/164/X1203
    pattern_double_slash = re.compile(r"([A-Za-z]{2})//([A-Za-z0-9]{2})/([A-Za-z0-9]{3})/([A-Za-z0-9]{5})")
    # 格式二（單斜線）：兩個英文字母 + / + 兩個英文字母 + / + 兩位英數 + / + 三位英數 + / + 五位英數，例如 AT/BC/15/112/F2521
    pattern_single_slash = re.compile(r"([A-Za-z]{2})/([A-Za-z]{2})/([A-Za-z0-9]{2})/([A-Za-z0-9]{3})/([A-Za-z0-9]{5})")
    
    # 3. 優先進行「無空白特徵匹配」
    match_double = pattern_double_slash.search(stripped_text)
    if match_double:
        part1 = match_double.group(1).upper()
        # 移除單斜線並合併其餘部分
        part2 = (match_double.group(2) + match_double.group(3) + match_double.group(4)).upper()
        return f"{part1} {part2}"
        
    match_single = pattern_single_slash.search(stripped_text)
    if match_single:
        # 單斜線情境：所有部分都保留並以空格相連
        parts = [match_single.group(i).upper() for i in range(1, 6)]
        return " ".join(parts)
        
    # 4. 備用保險方案：如果「無空白特徵匹配」因非標準格式失敗，改用原關鍵字掃描定位
    match_kw = re.search(r"報\s*單\s*號\s*碼\s*(?:[\(（]\s*3\s*[\)）])?\s*([A-Za-z0-9/\\_-]+)", text)
    raw_no = ""
    if match_kw:
        raw_no = match_kw.group(1).strip()
        
    if not raw_no:
        for line in text.split("\n"):
            if "報單號碼" in line:
                clean_line = line.replace("報單號碼(3)", "").replace("報單號碼", "").replace("(3)", "").strip()
                fallback_match = re.search(r"([A-Za-z0-9/\\_-]+)", clean_line)
                if fallback_match:
                    raw_no = fallback_match.group(1).strip()
                    break

    if not raw_no:
        return ""

    # 將備用方案抓取到的內容轉換為條碼格式
    if "//" in raw_no:
        parts = raw_no.split("//")
        part1 = parts[0].strip().upper()
        part2 = parts[1].replace("/", "").replace("\\", "").strip().upper()
        barcode_no = f"{part1} {part2}"
    else:
        barcode_no = raw_no.replace("/", " ").replace("\\", " ")
        barcode_no = re.sub(r"\s+", " ", barcode_no).strip().upper()
        
    return barcode_no


def sanitize_filename(name):
    """
    將提取到的條碼號碼格式化為電腦支援的安全檔案名稱（保留空白以便對齊）
    """
    if not name:
        return ""
    # 允許保留英文、數字、減號、底線與空格 (\s)
    safe_name = re.sub(r"[^A-Za-z0-9\s_\-]", "", name)
    # 移除重複的空格與減號
    safe_name = re.sub(r"\s+", " ", safe_name)
    safe_name = re.sub(r"-+", "-", safe_name).strip()
    return safe_name


def process_pdf(pdf_bytes):
    """
    處理 PDF 檔案，提取報單號碼條碼化並將指定座標區域塗白
    """
    # 從記憶體讀取 PDF 位元組
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    
    dec_no = ""
    # 1. 嘗試在第一頁提取報單號碼並轉換為條碼格式
    if len(doc) > 0:
        raw_dec_no = extract_declaration_barcode_no(doc[0])
        dec_no = sanitize_filename(raw_dec_no)

    # 2. 逐頁進行塗白處理
    for page_num in range(len(doc)):
        page = doc[page_num]
        rect = page.rect
        width = rect.width
        height = rect.height
        
        # ----------------------------------------------------
        # 1. 處理【第 1 頁】專有的總金額欄位
        # ----------------------------------------------------
        if page_num == 0:
            # 右上角的「發票總金額」與「離岸價格(新臺幣)」大格子
            inv_sum_rect = fitz.Rect(
                width * 0.73, 
                height * inv_top, 
                width * 0.95, 
                height * inv_bottom
            )
            page.draw_rect(inv_sum_rect, color=(1, 1, 1), fill=(1, 1, 1))
            
            # 右下角的「總離岸價格 (新臺幣)」
            total_fob_rect = fitz.Rect(
                width * 0.65, 
                height * fob_top, 
                width * 0.95, 
                height * fob_bottom
            )
            page.draw_rect(total_fob_rect, color=(1, 1, 1), fill=(1, 1, 1))

        # ----------------------------------------------------
        # 2. 處理【每一頁】商品明細表格中的「離岸價格」整欄
        # ----------------------------------------------------
        table_fob_column = fitz.Rect(
            width * col_left,    # 欄位左邊界
            height * col_top,    # 表格上邊界
            width * col_right,   # 欄位右邊界
            height * col_bottom  # 表格下邊界
        )
        page.draw_rect(table_fob_column, color=(1, 1, 1), fill=(1, 1, 1))

        # ----------------------------------------------------
        # 3. 處理【每一頁】商品明細表格中的「單價與金額」整欄
        # ----------------------------------------------------
        table_price_column = fitz.Rect(
            width * col_price_left,    # 單價欄位左邊界
            height * col_price_top,    # 單價表格上邊界
            width * col_price_right,   # 單價欄位右邊界
            height * col_price_bottom  # 單價表格下邊界
        )
        page.draw_rect(table_price_column, color=(1, 1, 1), fill=(1, 1, 1))

    # 將修改後的 PDF 寫入記憶體 buffer
    out_pdf_bytes = doc.write()
    doc.close()
    return out_pdf_bytes, dec_no


# 建立拖曳上傳區 (設定 accept_multiple_files=True 啟用多檔上傳)
uploaded_files = st.file_uploader(
    "👉 請拖入或選擇一至多個要處理的出口報單 PDF 檔案", 
    type=["pdf"],
    accept_multiple_files=True
)

if uploaded_files:
    processed_results = []
    
    # 顯示處理中的動畫
    with st.spinner(f"正在分析並抹除 {len(uploaded_files)} 個檔案中的金額與單價..."):
        for uploaded_file in uploaded_files:
            try:
                # 讀取上傳的檔案
                file_bytes = uploaded_file.read()
                # 呼叫去金額與條碼號碼提取功能
                processed_pdf, dec_no = process_pdf(file_bytes)
                
                # 決定匯出檔名：優先採用轉換後的報單條碼號碼，若無，則採用原檔名
                if dec_no:
                    out_filename = f"{dec_no}_已去金額與單價.pdf"
                    display_status = f"✅ 成功辨識報單號碼(3)條碼格式：`{dec_no}`"
                else:
                    base_name = uploaded_file.name[:-4] if uploaded_file.name.lower().endswith('.pdf') else uploaded_file.name
                    out_filename = f"{base_name}_已去金額與單價.pdf"
                    display_status = "⚠️ 未偵測到報單號碼，已採用原檔名命名"

                processed_results.append({
                    "original_name": uploaded_file.name,
                    "out_name": out_filename,
                    "data": processed_pdf,
                    "status": display_status
                })
            except Exception as e:
                st.error(f"❌ 處理檔案 {uploaded_file.name} 時發生錯誤：{str(e)}")

    if processed_results:
        st.success(f"🎉 成功處理 {len(processed_results)} 個檔案！")
        
        # 1. 如果上傳多於 1 個檔案，提供一鍵打包下載的 ZIP 鈕
        if len(processed_results) > 1:
            st.markdown("### 📦 批次打包下載")
            
            # 在記憶體中建立 ZIP 壓縮檔
            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w") as zip_file:
                for item in processed_results:
                    # 將 PDF 以抓取到的條碼號碼為名封裝進 ZIP
                    zip_file.writestr(item["out_name"], item["data"])
            
            st.download_button(
                label="📥 一鍵下載所有已處理 PDF (ZIP 壓縮檔)",
                data=zip_buffer.getvalue(),
                file_name="出口報單_全部打包.zip",
                mime="application/zip",
                use_container_width=True
            )
            st.write("---")

        # 2. 列出個別檔案的下載清單
        st.markdown("### 📄 個別檔案下載與辨識狀態")
        for item in processed_results:
            # 建立三欄排版：原檔名 -> 狀態 -> 下載按鈕
            col_file_name, col_status, col_btn = st.columns([2, 3, 1])
            with col_file_name:
                st.write(f"📄 {item['original_name']}")
            with col_status:
                st.markdown(item["status"])
            with col_btn:
                st.download_button(
                    label="下載 PDF",
                    data=item["data"],
                    file_name=item["out_name"],
                    mime="application/pdf",
                    key=item['original_name'] # 必須提供唯一的 key
                )
        
        st.balloons() # 播放成功慶祝動畫
else:
    # 未上傳時的提示畫面
    st.info("💡 提示：你可以同時將多份報單拉進來。系統會自動抓取各自的「報單號碼(3)」並轉換成條碼文字格式分開命名！")
