提瓦特奇幻冒險 RPG — 自訂角色圖片資料夾 (assets/)
=================================================

你可以直接將角色的圖片檔案（建議使用 PNG 透明背景，也支援 GIF）放入對應子資料夾來替換內建像素模型：

1. assets/portraits/<角色id>.png
   - 替換「半身頭像卡 / 派蒙頭像 / 圖鑑頭像 / 出戰隊伍頭像」
   - 全部 40 位角色 + 派蒙（共 41 張）已全數完成替換！
     traveler（旅行者）、paimon（派蒙）、zhongli（鍾離）、yelan（夜蘭）、venti（溫迪）、
     raiden（雷電將軍）、nahida（納西妲）、furina（芙寧娜）、diluc（迪盧克）、ganyu（甘雨）、
     bennett（班尼特）、xingqiu（行秋）、hutao（胡桃）、kazuha（楓原萬葉）、ayaka（神里綾華）、
     yoimiya（宵宮）、ningguang（凝光）、amber（安柏）、klee（可莉）、jean（琴）、
     ayato（神里綾人）、mona（莫娜）、fischl（菲謝爾）、barbara（芭芭拉）、razor（雷澤）、
     noelle（諾艾爾）、diona（迪奧娜）、xiao（魈）、cyno（賽諾）、sucrose（砂糖）、
     baizhu（白朮）、navia（娜維婭）、neuvillette（那維萊特）、alhaitham（艾爾海森）、keqing（刻晴）、
     kaeya（凱亞）、yae_miko（八重神子）、arlecchino（阿蕾奇諾）、wanderer（流浪者）、tighnari（提納里）、lisa（麗莎）

2. assets/fullbody/<角色id>.png
   - 替換「裝備武器 / 聖遺物 / 角色故事頁面 / 元素爆發大招動畫」的全身立繪

3. assets/chibi/<角色id>.png
   - 替換「第三人稱 WASD 探索地圖」上行走的小人精靈

常見角色 id（完整清單見 data/characters.json）：
traveler, paimon, venti, zhongli, raiden, nahida, furina,
diluc, ganyu, hutao, xingqiu, bennett, kazuha, ayaka, ningguang,
yoimiya, yelan, alhaitham, neuvillette, yae_miko, arlecchino, amber,
jean, lisa, kaeya, noelle, barbara, klee, razor, fischl, sucrose,
mona, diona, xiao, keqing, tighnari, cyno, wanderer, ayato, navia, baizhu

提示：
- 圖片會自動等比例縮放至介面尺寸；若未放置某角色的圖片，會自動沿用原本內建的像素模型。
- 若使用有純色四角的圓形截圖（如遊戲頭像截圖），載入時會自動將外圍角落去背。
