def render_insights_gif(
    daily_series,
    current_requests: int,
    current_success: int,
    current_streak: int,
):
    """Render a compact 16-frame usage dashboard GIF in memory.

    This function is synchronous by design; callers should use asyncio.to_thread
    so Pillow's rasterization never blocks the Discord event loop.
    """
    import io

    from PIL import Image, ImageDraw, ImageFont

    width, height = 720, 340
    bg = "#1e1f22"
    card = "#2b2d31"
    white = "#ffffff"
    muted = "#949ba4"
    orange = "#f97316"
    baseline = "#3f4147"

    counts = [max(0, int(row[1])) for row in daily_series[-14:]]
    counts = ([0] * (14 - len(counts))) + counts
    max_count = max(counts, default=0)
    final_values = (
        max(0, int(current_requests)),
        max(0, int(current_success)),
        max(0, int(current_streak)),
    )

    def font(size, bold=False):
        candidates = (
            ("DejaVuSans-Bold.ttf", "DejaVuSans.ttf")
            if bold
            else ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")
        )
        for candidate in candidates:
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                continue
        return ImageFont.load_default()

    label_font = font(15)
    stat_font = font(34, bold=True)
    chart_title_font = font(13, bold=True)
    day_font = font(10)

    # 14 bars fit evenly within the lower card; labels remain legible on mobile.
    chart_left, chart_right = 48, 672
    plot_top, plot_bottom = 181, 284
    bar_width = 25
    slot = (chart_right - chart_left) / 14
    max_bar_height = plot_bottom - plot_top

    frames = []
    for frame_index in range(16):
        if frame_index == 15:
            progress = 1.0
        else:
            t = frame_index / 15
            progress = 1 - (1 - t) ** 3

        frame = Image.new("RGB", (width, height), bg)
        draw = ImageDraw.Draw(frame)

        # Three equal stat cards.
        outer_x, gap, box_w, box_y, box_h = 24, 12, 216, 18, 104
        for i, (value, label) in enumerate(zip(final_values, ("requests", "succeeded", "day streak"))):
            x = outer_x + i * (box_w + gap)
            draw.rounded_rectangle((x, box_y, x + box_w, box_y + box_h), radius=14, fill=card)
            shown = int(value * progress)
            suffix = "%" if i == 1 else ""
            value_text = f"{shown:,}{suffix}"
            bbox = draw.textbbox((0, 0), value_text, font=stat_font)
            text_w = bbox[2] - bbox[0]
            draw.text((x + (box_w - text_w) / 2, box_y + 15), value_text, font=stat_font, fill=white)
            label_bbox = draw.textbbox((0, 0), label, font=label_font)
            label_w = label_bbox[2] - label_bbox[0]
            draw.text((x + (box_w - label_w) / 2, box_y + 67), label, font=label_font, fill=muted)

        # Chart card and its 14 aligned daily bars.
        draw.rounded_rectangle((24, 136, 696, 322), radius=14, fill=card)
        draw.text((44, 151), "REQUESTS  /  LAST 14 DAYS", font=chart_title_font, fill=white if frame_index == 15 else muted)
        # A tiny header accent keeps every animation frame distinct, including
        # zero-activity dashboards where all data bars would otherwise be blank.
        accent_width = max(1, int(100 * progress))
        draw.rounded_rectangle((44, 170, 44 + accent_width, 172), radius=1, fill=orange)
        draw.line((chart_left, plot_bottom, chart_right, plot_bottom), fill=baseline, width=2)

        for i, count in enumerate(counts):
            center = chart_left + slot * (i + 0.5)
            x0 = int(round(center - bar_width / 2))
            x1 = x0 + bar_width
            target_h = max(2, int(round(count / max_count * max_bar_height))) if max_count and count else 0
            bar_h = int(target_h * progress)
            if count == 0:
                draw.rounded_rectangle(
                    (x0, plot_bottom - 2, x1, plot_bottom),
                    radius=1,
                    fill=baseline,
                )
            elif bar_h > 0:
                y0 = plot_bottom - bar_h
                # Rounded rectangle, then square its lower corners for rounded tops only.
                draw.rounded_rectangle((x0, y0, x1, plot_bottom), radius=7, fill=orange)
                if bar_h > 7:
                    draw.rectangle((x0, y0 + 7, x1, plot_bottom), fill=orange)

            day_label = str(daily_series[-14 + i][0][-2:]) if len(daily_series) >= 14 else str(i + 1)
            day_bbox = draw.textbbox((0, 0), day_label, font=day_font)
            day_w = day_bbox[2] - day_bbox[0]
            draw.text((center - day_w / 2, 294), day_label, font=day_font, fill=muted)

        frames.append(frame)

    output = io.BytesIO()
    frames[0].save(
        output,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=([55] * 15) + [4000],
        loop=0,
        disposal=2,
        optimize=True,
    )
    output.seek(0)
    return output
