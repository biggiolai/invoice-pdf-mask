import streamlit as st
import fitz  # PyMuPDF
import io
import zipfile

# 設定網頁標題與外觀
st.set_page_config(
    page_title="出口報單金額遮蔽工具(批次版)",
    page_icon="📄",
    layout="centered"
)

# 網頁主標題與介紹
st.title("📄 出口報單 - 金額與單價自動遮蔽工具 (批次版)")
st.markdown("""
這個工具可以協助你**同時批次處理多個檔案**，一秒塗白出口報單中的「離岸價格」、「單價與金額」以及相關總額欄位，同時 **100% 完美保留原始表格排版與綠色格子**。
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
col_price_left = st.sidebar.slider("單價欄位左邊界 (比例)", 0.40, 0.80, 0.63, 0.01)
col_price_right = st.sidebar.slider("單價欄位右邊界 (比例)", 0.50, 0.90, 0.67, 0.01)
col_price_top = st.sidebar.slider("單價欄位上邊界 (比例)", 0.05, 0.40, 0.15, 0.01)
col_price_bottom = st.sidebar.slider("單價欄位下邊界 (比例)", 0.70, 0.98, 0.90, 0.01)

# 3. 第一頁專有金額微調
st.sidebar.subheader("3. 第一頁專有總額欄位")
inv_top = st.sidebar.slider("第一頁右上發票總額上邊界", 0.05, 0.20, 0.12, 0.01)
inv_bottom = st.sidebar.slider("第一頁右上發票總額下邊界", 0.15, 0.30, 0.23, 0.01)
fob_top = st.sidebar.slider("第一頁右下總離岸價格上邊界", 0.35, 0.55, 0.45, 0.01)
fob_bottom = st.sidebar.slider("第一頁右下總離岸價格下邊界", 0.45, 0.65, 0.52, 0.01)

def process_pdf(pdf_bytes):
    """
    處理 PDF 檔案，將指定座標區域塗白
    """
    # 從記憶體讀取 PDF 位元組，避免產生暫存檔
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    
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
    return out_pdf_bytes

# 建立拖曳上傳區 (設定 accept_multiple_files=True 啟用多檔上傳)
uploaded_files = st.file_uploader(
    "👉 請拖入或選擇一至多個要處理的出口報單 PDF 檔案", 
    type=["pdf"],
    accept_multiple_files=True
)

if uploaded_files:
    processed_results = []
    
    # 顯示處理中的動畫
    with st.spinner(f"正在為您抹除 {len(uploaded_files)} 個檔案的金額與單價中..."):
        for uploaded_file in uploaded_files:
            try:
                # 讀取上傳的檔案
                file_bytes = uploaded_file.read()
                # 呼叫去金額函式
                processed_pdf = process_pdf(file_bytes)
                processed_results.append({
                    "name": uploaded_file.name,
                    "data": processed_pdf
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
                    zip_file.writestr(f"已去金額與單價_{item['name']}", item["data"])
            
            st.download_button(
                label="📥 一鍵下載所有已處理 PDF (ZIP 壓縮檔)",
                data=zip_buffer.getvalue(),
                file_name="出口報單_已去金額與單價_全部打包.zip",
                mime="application/zip",
                use_container_width=True
            )
            st.write("---")

        # 2. 列出個別檔案的下載按鈕
        st.markdown("### 📄 個別檔案下載")
        for item in processed_results:
            col_file_name, col_btn = st.columns([3, 1])
            with col_file_name:
                st.write(f"✓ {item['name']}")
            with col_btn:
                st.download_button(
                    label="下載 PDF",
                    data=item["data"],
                    file_name=f"已去金額與單價_{item['name']}",
                    mime="application/pdf",
                    key=item['name'] # 必須為每個按鈕提供唯一的 key
                )
        
        st.balloons() # 播放成功慶祝動畫
else:
    # 未上傳時的提示畫面
    st.info("💡 提示：你可以同時選取多個 PDF 檔案一起拉進來。處理完成後，可以直接打包下載 ZIP，也可以分開點選下載。")