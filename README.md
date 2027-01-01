# aptv-playlist

个人 APTV IPTV 订阅源，每 6 小时由 GitHub Actions 自动同步上游源并重新构建。

## 订阅地址

```
https://raw.githubusercontent.com/mingliu91/aptv-playlist/main/playlist.m3u
```

在 APTV 中添加远程订阅，粘贴上面的地址即可。

## 频道分组

央视、卫视、城市、港澳台、日本、韩国、美国、欧洲、国际，共约 330 个频道。

## 构建方式

- `archive/iptv_collection.m3u`：上游完整源（cs3306/IPTV-Sources），每 6 小时同步
- `scripts/build_playlist.py`：筛选、分组、去重，并对候选源做存活探测后生成 `playlist.m3u`
- 央视与卫视使用 best-fan/iptv-sources 专用源

本地构建：

```bash
CHECK_STREAMS=1 python scripts/build_playlist.py
```

不设置 `CHECK_STREAMS` 时跳过存活探测，构建更快但可能包含失效源。
