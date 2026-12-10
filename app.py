import streamlit as st
import pandas as pd
import psycopg2
from datetime import datetime

# 1. 網頁基本設定
st.set_page_config(page_title="社區剩食共享與媒合平台", page_icon="🌱", layout="wide")

# 2. 連接雲端 PostgreSQL 資料庫 (透過 Streamlit Secrets 安全讀取連線網址)
def get_connection():
    return psycopg2.connect(st.secrets["DB_URL"])

# 初始化雲端資料表與預設測試資料 (只需執行一次)
def init_db():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS Member (
            MemberID SERIAL PRIMARY KEY,
            Name VARCHAR(50),
            Region VARCHAR(50),
            Type VARCHAR(20)
        );
        CREATE TABLE IF NOT EXISTS Store (
            StoreID SERIAL PRIMARY KEY,
            StoreName VARCHAR(100),
            Category VARCHAR(50)
        );
        CREATE TABLE IF NOT EXISTS FoodItem (
            FoodItemID SERIAL PRIMARY KEY,
            StoreID INT REFERENCES Store(StoreID),
            ItemName VARCHAR(100),
            FoodCategory VARCHAR(50),
            OriginalPrice INT,
            DiscountPrice INT,
            Quantity INT,
            Deadline VARCHAR(20)
        );
        CREATE TABLE IF NOT EXISTS Reservation (
            ReservationID SERIAL PRIMARY KEY,
            GeneralMemberID INT REFERENCES Member(MemberID),
            FoodItemID INT REFERENCES FoodItem(FoodItemID),
            ReservedQty INT,
            OrderTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            Status VARCHAR(20)
        );
        CREATE TABLE IF NOT EXISTS Favorite (
            FavoriteID SERIAL PRIMARY KEY,
            GeneralMemberID INT REFERENCES Member(MemberID),
            StoreID INT REFERENCES Store(StoreID),
            UNIQUE(GeneralMemberID, StoreID)
        );
    ''')
    
    # 檢查是否已有資料，若無則寫入預設資料
    cur.execute("SELECT COUNT(*) FROM Member;")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO Member (Name, Region, Type) VALUES ('王同學', '學餐一樓', 'General'), ('元氣老闆', '學餐一樓', 'Store');")
        cur.execute("INSERT INTO Store (StoreName, Category) VALUES ('學餐-元氣健康便當', '學餐一樓'), ('校門口-麥香手工麵包', '校門口商圈');")
        cur.execute('''
            INSERT INTO FoodItem (StoreID, ItemName, FoodCategory, OriginalPrice, DiscountPrice, Quantity, Deadline) VALUES
            (1, '招牌低卡雞胸便當', '便當/正餐', 110, 55, 3, '13:30'),
            (1, '和風蒲燒鯛魚便當', '便當/正餐', 120, 60, 2, '13:30'),
            (2, '日式紅豆菠蘿麵包(2入)', '麵包/烘焙', 80, 40, 4, '21:00'),
            (2, '總匯燻雞三明治', '御飯糰/三明治', 65, 30, 2, '20:30');
        ''')
        # 預設一筆已取貨紀錄，讓系統有歷史偏好與減碳數據
        cur.execute("INSERT INTO Reservation (GeneralMemberID, FoodItemID, ReservedQty, Status) VALUES (1, 1, 1, '已取貨');")
        cur.execute("INSERT INTO Favorite (GeneralMemberID, StoreID) VALUES (1, 1) ON CONFLICT DO NOTHING;")
    
    conn.commit()
    cur.close()
    conn.close()

# 執行初始化
try:
    init_db()
except Exception as e:
    st.error(f"雲端資料庫連線失敗，請檢查 Secrets 設定：{e}")
    st.stop()

# 3. 頂部標題與角色切換
st.title("🌱 社區剩食共享與媒合平台 (雲端大數據版)")
role = st.sidebar.radio("切換系統操作視野", ["👤 一般會員端 (學生/居民)", "🏪 店家管理後台", "📊 大數據分析與 SDG 儀表板"])

conn = get_connection()

# ==========================================
# 視野一：一般會員端
# ==========================================
if role == "👤 一般會員端 (學生/居民)":
    # 計算 SDG 減碳效益 (規格 5.3)
    df_picked = pd.read_sql("SELECT SUM(ReservedQty) as total FROM Reservation WHERE Status = '已取貨'", conn)
    total_saved = int(df_picked['total'].iloc[0] or 0)
    waste_g = round(total_saved * 110.23, 2)
    co2_kg = round(total_saved * 2.7, 2)

    st.success(f"**王同學的個人碳賬戶**：累計拯救 **{total_saved}** 份剩食 ｜ 減少浪費 **{waste_g} g** ｜ 減碳 **{co2_kg} kg CO₂e**")

    # 個人化智慧推薦 (規格 3.6 & 5.1)
    st.subheader("✨ 為您智慧推薦 (基於歷史行為關聯分析)")
    pref_query = """
        SELECT f.FoodCategory, COUNT(*) as cnt 
        FROM Reservation r JOIN FoodItem f ON r.FoodItemID = f.FoodItemID 
        WHERE r.GeneralMemberID = 1 AND r.Status = '已取貨'
        GROUP BY f.FoodCategory ORDER BY cnt DESC LIMIT 1
    """
    df_pref = pd.read_sql(pref_query, conn)
    fav_cat = df_pref['foodcategory'].iloc[0] if not df_pref.empty else '便當/正餐'
    st.caption(f"系統偵測您最常拯救的類別為：**{fav_cat}**，優先為您推薦以下即期美食：")

    rec_df = pd.read_sql(f"""
        SELECT f.ItemName, s.StoreName, s.Category, f.DiscountPrice, f.Quantity 
        FROM FoodItem f JOIN Store s ON f.StoreID = s.StoreID 
        WHERE f.FoodCategory = '{fav_cat}' AND f.Quantity > 0
    """, conn)
    for _, row in rec_df.iterrows():
        st.info(f"🔥 **[{row['category']}] {row['storename']}** - {row['itemname']} (特價 ${row['discountprice']} / 剩餘 {row['quantity']} 份)")

    # 區域與類別篩選 (規格 3.1 ~ 3.3)
    st.subheader("🍱 即時剩食列表 (雲端即時庫存)")
    col1, col2 = st.columns(2)
    area_filter = col1.selectbox("區域篩選", ["全部區域", "學餐一樓", "校門口商圈"])
    cat_filter = col2.selectbox("食物類別", ["全部類別", "便當/正餐", "麵包/烘焙", "御飯糰/三明治"])

    query = """
        SELECT f.FoodItemID, s.Category as 區域, s.StoreName as 店家, f.ItemName as 商品名稱, 
               f.FoodCategory as 類別, f.OriginalPrice as 原價, f.DiscountPrice as 特價, 
               f.Quantity as 剩餘庫存, f.Deadline as 截止時間
        FROM FoodItem f JOIN Store s ON f.StoreID = s.StoreID WHERE f.Quantity > 0
    """
    if area_filter != "全部區域":
        query += f" AND s.Category = '{area_filter}'"
    if cat_filter != "全部類別":
        query += f" AND f.FoodCategory = '{cat_filter}'"

    items_df = pd.read_sql(query, conn)
    
    for _, row in items_df.iterrows():
        c1, c2 = st.columns([4, 1])
        c1.write(f"**[{row['區域']}] {row['店家']}** - {row['商品名稱']} ({row['類別']}) | 原價 ~~${row['原價']}~~ **特價 ${row['特價']}** | 庫存: **{row['剩餘庫存']}** | 截止: {row['截止時間']}")
        if c2.button("立即預約", key=f"book_{row['fooditemid']}"):
            cur = conn.cursor()
            # 交易鎖定防超賣 (規格 9.2)
            cur.execute("SELECT Quantity FROM FoodItem WHERE FoodItemID = %s FOR UPDATE;", (row['fooditemid'],))
            qty = cur.fetchone()[0]
            if qty > 0:
                cur.execute("UPDATE FoodItem SET Quantity = Quantity - 1 WHERE FoodItemID = %s;", (row['fooditemid'],))
                cur.execute("INSERT INTO Reservation (GeneralMemberID, FoodItemID, ReservedQty, Status) VALUES (1, %s, 1, '已預約');", (row['fooditemid'],))
                conn.commit()
                st.toast(f"✅ 成功預約【{row['商品名稱']}】！資料已寫入雲端資料庫。")
                st.rerun()
            else:
                st.error("抱歉，該商品剛剛已被搶購一空！")

    # 常用愛店清單 (規格 3.7)
    st.divider()
    fav_df = pd.read_sql("SELECT s.StoreName, s.Category FROM Favorite fav JOIN Store s ON fav.StoreID = s.StoreID WHERE fav.GeneralMemberID = 1", conn)
    fav_list = [f"{r['storename']} ({r['category']})" for _, r in fav_df.iterrows()]
    st.write(f"❤️ **我的常用愛店清單 (取貨核銷後自動加入)**： {'、'.join(fav_list) if fav_list else '尚無紀錄'}")

# ==========================================
# 視野二：店家管理後台
# ==========================================
elif role == "🏪 店家管理後台":
    st.subheader("➕ 快速上架即期剩食 (即時同步至雲端)")
    with st.form("add_food_form"):
        c1, c2, c3 = st.columns(3)
        store_opt = c1.selectbox("選擇店家", ["1 - 學餐-元氣健康便當", "2 - 校門口-麥香手工麵包"])
        item_name = c2.text_input("商品名稱", "日式照燒雞腿便當")
        food_cat = c3.selectbox("食物類別", ["便當/正餐", "麵包/烘焙", "御飯糰/三明治", "飲品"])
        
        c4, c5, c6, c7 = st.columns(4)
        orig_p = c4.number_input("原價", min_value=10, value=100)
        disc_p = c5.number_input("剩食特價", min_value=0, value=50)
        qty = c6.number_input("剩餘數量", min_value=1, value=3)
        deadline = c7.text_input("領取截止時間", "20:00")
        
        if st.form_submit_button("上架商品至雲端"):
            store_id = int(store_opt.split(" - ")[0])
            cur = conn.cursor()
            cur.execute("""
                INSERT INTO FoodItem (StoreID, ItemName, FoodCategory, OriginalPrice, DiscountPrice, Quantity, Deadline)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (store_id, item_name, food_cat, orig_p, disc_p, qty, deadline))
            conn.commit()
            st.success(f"🎉 商品【{item_name}】已成功上架至雲端資料庫！")

    st.divider()
    st.subheader("📋 預約訂單管理與狀態追蹤")
    orders_df = pd.read_sql("""
        SELECT r.ReservationID, m.Name as 會員, f.ItemName as 商品, f.StoreID, r.ReservedQty as 數量, r.Status as 狀態, r.OrderTime as 預約時間
        FROM Reservation r
        JOIN Member m ON r.GeneralMemberID = m.MemberID
        JOIN FoodItem f ON r.FoodItemID = f.FoodItemID
        ORDER BY r.ReservationID DESC
    """, conn)

    for _, row in orders_df.iterrows():
        c1, c2, c3 = st.columns([4, 1, 1])
        c1.write(f"訂單 **#{row['reservationid']}** | 會員: {row['會員']} | 商品: **{row['商品']}** (數量: {row['數量']}) | 狀態: **{row['狀態']}**")
        if row['狀態'] == '已預約':
            if c2.button("✅ 確認取貨核銷", key=f"pick_{row['reservationid']}"):
                cur = conn.cursor()
                cur.execute("UPDATE Reservation SET Status = '已取貨' WHERE ReservationID = %s;", (row['reservationid'],))
                # 自動觸發愛店收藏 (規格 3.7)
                cur.execute("INSERT INTO Favorite (GeneralMemberID, StoreID) VALUES (1, %s) ON CONFLICT DO NOTHING;", (int(row['storeid']),))
                conn.commit()
                st.toast("❤️ 核銷完成！系統已自動將該店家加入會員的「常用愛店清單」！")
                st.rerun()
            if c3.button("⚠️ 模擬逾時釋出", key=f"exp_{row['reservationid']}"):
                cur = conn.cursor()
                cur.execute("UPDATE Reservation SET Status = '逾時取消' WHERE ReservationID = %s;", (row['reservationid'],))
                cur.execute("UPDATE FoodItem SET Quantity = Quantity + %s WHERE ItemName = %s;", (int(row['數量']), row['商品']))
                conn.commit()
                st.toast("🔄 訂單已逾時取消，庫存已自動釋出回雲端！")
                st.rerun()

# ==========================================
# 視野三：大數據分析與 SDG 儀表板
# ==========================================
elif role == "📊 大數據分析與 SDG 儀表板":
    st.subheader("📊 平台大數據供需與永續減碳分析")
    
    # 1. 食物類別供需分佈 (資料聚合分析)
    cat_df = pd.read_sql("""
        SELECT f.FoodCategory as 食物類別, SUM(r.ReservedQty) as 累計拯救份數
