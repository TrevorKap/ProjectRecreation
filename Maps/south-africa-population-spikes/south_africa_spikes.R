#######################################################
# South Africa population density spike map, light editorial style
# (blush paper, yellow > orange > red spikes, serif title, city labels).
# Reuses prep/scene/city-locating helpers from ../dark_spikes.R.
#
#   SA_MODE=preview  fast OpenGL snapshot + city screen positions
#   SA_MODE=full     path-traced render + overlay
#   SA_MODE=mask     quarter-size render of the same scene with flat green land, used
#                    as an exact land mask for the cream plate in post
#   SA_MODE=overlay  re-run post + text overlay on the existing raw render
#######################################################
source("../dark_spikes.R")

BG <- "#fbf3f0"
cfg <- list(
    iso = "ZA", gpkg = "south-africa-population.gpkg", out = "south_africa",
    crs = "+proj=laea +lat_0=-29 +lon_0=25 +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs",
    # mainland only: drops the Prince Edward Islands (~47S)
    crop = c(xmin = 16, ymin = -35.5, xmax = 33.5, ymax = -21.5),
    size = 1300, out_px = 3200, zmult = 1.6, zoomk = 0.82, bg = BG, border_buf = 1, border_col = BG,
    ramp_pos = c(0, 0.005, 0.12, 0.45, 0.75, 0.94, 1),
    ramp_cols = c(BG, "#f6d77c", "#f3b23a", "#ee8421", "#df4321", "#a3172b", "#3d1236"),
    cities = data.frame(
        name = c("Johannesburg", "Pretoria", "Cape Town", "Durban", "Gqeberha", "Bloemfontein", "East London", "Polokwane"),
        lon = c(28.05, 28.19, 18.42, 31.03, 25.60, 26.21, 27.91, 29.45),
        lat = c(-26.20, -25.75, -33.92, -29.86, -33.96, -29.12, -33.02, -23.90),
        # label offset from the spike tip, as fractions of the short side (dy up, dx right)
        # placed by eye against the path-traced render: sky where there is room,
        # a paper-colored box where the label has to sit over busy ground
        dx = c(0.05, -0.13, -0.03, 0.11, -0.06, 0, 0.04, 0.04),
        dy = c(0.035, 0.03, 0.06, 0.05, 0.06, 0.05, -0.09, 0.07),
        box = c(FALSE, FALSE, TRUE, TRUE, TRUE, TRUE, TRUE, FALSE)),
    snap_km = 20
)

overlay_light <- function(img, pos, cfg) {
    sysfonts::font_add_google("Oranienbaum", "serif2")
    showtext::showtext_auto(); showtext::showtext_opts(dpi = 300)
    w <- magick::image_info(img)$width; h <- magick::image_info(img)$height
    ref <- min(w, h); pxmm <- 2.845 * 300 / 72
    sz <- function(frac) frac * ref / pxmm
    ink <- "#3b3634"; pad <- 0.07 * ref
    fl <- 0.022 * ref
    g <- ggplot2::ggplot() + ggplot2::xlim(0, w) + ggplot2::ylim(0, h) +
        ggplot2::annotate("text", x = pad, y = h - pad, label = "POPULATION DENSITY MAP", family = "serif2",
            size = sz(0.022), color = ink, hjust = 0, vjust = 1) +
        ggplot2::annotate("text", x = pad - 0.006 * ref, y = h - pad - 0.04 * ref, label = "SOUTH AFRICA", family = "serif2",
            size = sz(0.095), color = ink, hjust = 0, vjust = 1) +
        ggplot2::annotate("text", x = pad, y = h - pad - 0.155 * ref, label = "PRINCE EDWARD ISLANDS NOT SHOWN", family = "serif2",
            size = sz(0.019), color = ink, hjust = 0, vjust = 1) +
        ggplot2::annotate("text", x = w - pad, y = pad, family = "serif2", size = sz(0.017), color = ink, hjust = 1, vjust = 0,
            lineheight = 1.25, label = "DATA: KONTUR POPULATION 2022\nRENDERED IN R WITH RAYSHADER")
    for (k in seq_len(nrow(pos))) {
        if (is.na(pos$fx[k])) next
        px <- pos$fx[k] * w; py <- h - pos$fy[k] * h
        lx <- px + pos$dx[k] * ref; ly <- py + pos$dy[k] * ref
        g <- g + ggplot2::annotate("segment", x = px, xend = lx, y = py + 0.004 * ref, yend = if (pos$dy[k] < 0) ly + 0.03 * ref else ly - 0.006 * ref,
                color = ink, linewidth = 0.25, alpha = 0.7) +
            ggplot2::annotate(if (pos$box[k]) "label" else "text", x = lx, y = ly, label = toupper(pos$name[k]),
                family = "serif2", size = sz(0.022), color = ink, vjust = 0, fill = cfg$bg, label.size = 0,
                label.r = grid::unit(0, "pt"), label.padding = grid::unit(2, "pt"))
    }
    g <- g + ggplot2::theme_void() + ggplot2::theme(plot.margin = ggplot2::margin(0, 0, 0, 0),
        plot.background = ggplot2::element_rect(fill = NA, color = NA)) + ggplot2::coord_cartesian(expand = FALSE)
    tmp <- tempfile(fileext = ".png")
    ggplot2::ggsave(tmp, g, width = w / 300, height = h / 300, dpi = 300, bg = "transparent", limitsize = FALSE)
    magick::image_composite(img, magick::image_read(tmp) |> magick::image_scale(paste0(w, "x", h, "!")), operator = "over")
}

# The path tracer lights the ground plane a falloff gray (~#a6-#cb), not the paper color.
# Divide out a bilinear fit of the four corner ground tones so the ground reads as `bg`,
# then steepen everything darker than the paper (ratio^gam, gam > 1) so land and spikes
# separate from the background, and push saturation. The paper tone itself stays fixed.
lift_ground <- function(img, bg, gam = 1.7, sat = 150) {
    a <- as.numeric(magick::image_data(img, "rgb"))
    h <- dim(a)[1]; w <- dim(a)[2]
    patch <- function(y, x) apply(a[y + 0:40, x + 0:40, ], 3, median)
    tl <- patch(10, 10); tr <- patch(10, w - 50); bl <- patch(h - 50, 10); br <- patch(h - 50, w - 50)
    u <- rep((0:(w - 1)) / (w - 1), each = h); v <- rep((0:(h - 1)) / (h - 1), times = w)
    b <- grDevices::col2rgb(bg)[, 1] / 255
    for (k in 1:3) {
        f <- tl[k] * (1 - u) * (1 - v) + tr[k] * u * (1 - v) + bl[k] * (1 - u) * v + br[k] * u * v
        a[, , k] <- pmin(b[k] * (a[, , k] / f)^gam, 1)
    }
    a <- as.numeric(magick::image_data(magick::image_modulate(magick::image_read(a), saturation = sat), "rgb"))
    c0 <- apply(a[10 + 0:40, 10 + 0:40, ], 3, median)  # saturation tints the paper: scale it back
    for (k in 1:3) a[, , k] <- pmin(a[, , k] * b[k] / c0[k], 1)
    plate_land(a, b)
}

# Zero-population land shares the paper color, so the empty interior melts into the
# background. Using the rendered land mask (SA_MODE=mask), tint the land a pale cream like
# the Spain map's yellow ground, and flatten the path-tracer noise that the contrast curve
# brought up in the empty background.
plate_land <- function(a, b, tint = "#f6e4bd") {
    if (!file.exists(maskf)) return(magick::image_read(a))  # run SA_MODE=mask, then overlay
    g <- as.numeric(magick::image_data(magick::image_read(maskf), "rgb"))
    land <- (g[, , 2] - pmax(g[, , 1], g[, , 3])) > 0.04  # green land (lit or shaded) vs magenta ground and gray shadow
    m <- magick::image_read(array(as.numeric(land), dim = c(dim(land), 1))) |>
        magick::image_scale(paste0(dim(a)[2], "x", dim(a)[1], "!")) |> magick::image_blur(0, 1.5)
    m <- as.numeric(magick::image_data(m, "gray"))[, , 1]
    tn <- grDevices::col2rgb(tint)[, 1] / 255 / b
    for (k in 1:3) {
        dev <- abs(a[, , k] - b[k])
        keep <- pmin(pmax((dev - 0.015) / 0.04, 0), 1)  # soft snap of near-paper noise to paper
        bgk <- b[k] + keep * (a[, , k] - b[k])
        a[, , k] <- m * a[, , k] * tn[k] + (1 - m) * bgk
    }
    magick::image_read(pmin(a, 1))
}

mode <- Sys.getenv("SA_MODE", "preview")
posf <- paste0(cfg$out, "_pos.rds"); raw <- paste0(cfg$out, "_raw.png"); maskf <- paste0(cfg$out, "_mask.png")
if (mode != "overlay") {
    d <- prep_country(cfg)
    cat("grid", dim(d$pop_mat), " cap", d$cap, " total", d$total, "\n")
    if (mode == "mask") {
        # identical camera, only the texture changes; land is lifted a hair (~0.1% of the
        # tallest spike) so zero-population cells don't z-fight with the ground plane
        d$pop_mat <- d$pop_mat + 20
        build_scene(d, modifyList(cfg, list(ramp_cols = rep("#00ff00", length(cfg$ramp_cols)))))
        rayshader::render_highquality(filename = maskf, preview = FALSE, light = TRUE,
            lightdirection = 250, lightaltitude = 40, lightintensity = 500, interactive = FALSE,
            width = round(d$out_w / 4), height = round(d$out_h / 4), samples = 16,
            ground_material = rayrender::diffuse(color = "#ff00ff"), backgroundhigh = "#ff00ff", backgroundlow = "#ff00ff")
    } else {
    zs <- build_scene(d, cfg)
    Sys.sleep(1); rayshader::render_snapshot(paste0(cfg$out, "_preview.png"))
    pos <- locate_cities(d, cfg, zs, paste0(cfg$out, "_pt.png")); print(pos); saveRDS(pos, posf)
    }
    if (mode == "full") {
        rayshader::render_points(clear_previous = TRUE)
        rayshader::render_highquality(filename = raw, preview = FALSE, light = TRUE,
            lightdirection = 250, lightaltitude = 40, lightintensity = 500, interactive = FALSE,
            width = d$out_w, height = d$out_h, samples = 256,
            ground_material = rayrender::diffuse(color = BG), backgroundhigh = BG, backgroundlow = BG)
    }
    rgl::close3d()
}
if (mode %in% c("full", "overlay")) {
    pos <- readRDS(posf); pos[c("dx", "dy", "box")] <- cfg$cities[c("dx", "dy", "box")]
    img <- lift_ground(magick::image_read(raw), cfg$bg)
    h0 <- magick::image_info(img)$height
    img <- magick::image_extent(img, paste0(magick::image_info(img)$width, "x", round(h0 * 1.08)), gravity = "north", color = cfg$bg)
    pos$fy <- pos$fy * h0 / magick::image_info(img)$height
    safe_write(img, paste0(cfg$out, "_clean.png"))
    final <- overlay_light(img, pos, cfg)
    safe_write(final, paste0(cfg$out, "_population_2022.png"))
}
