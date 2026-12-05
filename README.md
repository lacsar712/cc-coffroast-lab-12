# 咖啡烘焙曲线台 · cc-coffroast-lab

其他垂类 · 咖啡烘焙曲线台（从零新建，禁同皮换骨）。

- 端口：**13900**
- 栈：flask
- 导航壳：top / 主题 caramel
- 主链：生豆入仓 → 烘焙批 → 温升曲线 → 一爆标记 → 出豆冷却 → 色泽杯测 → 含水复测 → 出厂封袋
- 登录：`dispatcher` / `coffroast`；`observer` / `coffroast`
- 禁同骨：渥堆/F0/扣留匣/放行证/轧染/切向/波美
- 15 切口：`题库/coffroast_15切口规划_20261204.md`
- CR-巴拿马-15 静置闸：出豆冷却计时未满禁止再检色；再检色只入 `cup_recheck` 单轨账，正式 `cup_color` 零增；拒因停杯测条，杯测间隔灯未满不涂绿，冷却间隔条与杯测详情同源核对。

```powershell
cd claude-workspace/scripts
python _smoke_lab_access.py --dir ..\cc-coffroast-lab --keep-up
```
