# OpenSimplex 島嶼工作室

本專題研究 Python 的 opensimplex 套件如何從種子與二維座標生成高度資料。從 [Notebook 導覽](OpenSimplex_專題導覽.ipynb) 的前三篇開始，可依序查看套件取樣、海平面實驗與地表分類。遊戲沿用同一份高度資料配置聚落、渲染場景並計算角色腳下的地面。

在 Windows 上雙擊 Start.cmd。此專案資料夾已有 Python 3.12（64 位元）的 Windows 套件。複製到另一台電腦時，可以只帶 studio.py、world.py、requirements.txt 和 Start.cmd，再用該電腦的 Python 安裝：

    python -m pip install -r requirements.txt
    python studio.py

## 操作

- 拖曳 3D 畫面左右旋轉總覽。輸入整數種子後按 Seed 或 Enter。
- Ocean % 控制水面占比，Relief 控制垂直起伏。提高 Ocean % 會減少露出水面的陸地。滑動時重建地形，選點也會重設。
- 點左側小地圖的空地，紅色十字是選定的位置。按 Explore 進入。藍色是水、磚紅色是建築、淺褐色是路。
- WASD 移動，滑鼠轉頭，空白鍵跳躍，快速連按兩次切換飛行。飛行時按住空白鍵上升、Shift 下降，可飛越水面；移回空地再雙按空白鍵降落。飛行速度為步行的 1.5 倍。左鍵發射火箭，房屋炸開時會散落碎片。聚落附近有雞走動，爆炸波及雞時會散出羽毛並留下血跡。Esc 開啟確認視窗，Resume 繼續探索，Return 回總覽。可沿陡坡行走。建築只有外觀。

## 程式導覽

world.py 使用 OpenSimplex 的 noise2 疊加三種頻率，建立可重現的高度場。海洋占比取樣自高度分布的百分位數，因此是近似值。島嶼大小控制取樣尺度，實際島數取決於種子。聚落選在有足夠乾地的位置，廣度優先搜尋為可達的聚落尋路。

studio.py 使用 Panda3D 將網格拆成三角形，繪製低多邊形地表、海面、房屋與小地圖。第一人稱相機使用與地表三角形一致的高度內插。smoke_check.py 可執行離屏地圖重建測試。


