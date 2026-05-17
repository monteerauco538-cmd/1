# 视频去水印工具（网页版 + 命令行）

现在提供两种方式：

- 网页版：上传视频 + 鼠标框选水印区域后在线处理
- 命令行：`video_dewatermark.py`

## 1) 网页版启动

先安装依赖：

```bash
pip install flask
```

启动：

```bash
python3 app.py
```

打开浏览器访问：

- `http://127.0.0.1:5000`

## 2) 网页版怎么用

1. 上传视频文件。
2. 在下方预览区暂停到有水印的一帧。
3. 鼠标拖拽框选水印区域，`x/y/w/h` 会自动填充。
4. 点“开始去水印”，处理完成后下载结果。

## 3) 命令行用法

```bash
python3 video_dewatermark.py input.mp4 output.mp4 \
  --mode delogo --x 1700 --y 20 --w 180 --h 80
```

## 参数说明（两端共通）

- `mode`: `delogo | blur | crop`
- `x y w h`: 水印区域（左上角坐标 + 宽高）
- `blur_sigma`: 模糊强度
- `crf`: 视频质量（越小越清晰）
- `audio`: `copy` 或 `aac`
- `preview_seconds`: 仅导出前 N 秒用于快速预览

## 注意

- 适用于静态水印；动态水印需要更复杂的跟踪方案。
- 请仅处理有合法权限的视频。
