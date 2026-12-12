# Stage 2: rayshader spike render + projected city-label positions.
# MODE=test -> quick snapshot (render_test.png); MODE=hq -> path-traced render (sweden_raw.png).
mode <- Sys.getenv("MODE", "test")
suppressMessages(lapply(c("rayshader", "rgl"), library, character.only = TRUE))

d <- readRDS("pop_mat.rds")
pop_mat <- d$pop_mat
cities <- d$cities

zscale <- as.numeric(Sys.getenv("ZSCALE", "12"))
phi <- as.numeric(Sys.getenv("PHI", "52"))
theta <- as.numeric(Sys.getenv("THETA", "0"))
# SCALE=1 (2400x3000) came out washed-out white (no lavender/pink); 0.6 renders correctly.
zoom <- as.numeric(Sys.getenv("ZOOM", "0.8"))
sc <- as.numeric(Sys.getenv("SCALE", "0.6"))
W <- round(2400 * sc); H <- round(3000 * sc) # 4:5 canvas, room beside the north for the title

# Lavender base -> orchid -> magenta (Italia reference); density^0.4 so mid-density still reads pink
cols <- c("#ddd8f3", "#c0b8ee", "#d79be0", "#e15fae", "#b5126b")
texture <- grDevices::colorRampPalette(cols)(256)

pop_mat |>
    (function(m) m^0.4)() |>
    rayshader::height_shade(texture = texture) |>
    rayshader::plot_3d(
        heightmap = pop_mat, solid = FALSE, soliddepth = 0, zscale = zscale,
        shadowdepth = 0, shadow_darkness = .9,
        windowsize = c(W, H) / (4 * sc), phi = phi, theta = theta, zoom = zoom, fov = 0,
        background = "#fcf5f1"
    )
rayshader::render_camera(phi = phi, theta = theta, zoom = zoom, fov = 0)

# Label anchors: peak hex near each city, projected to the window
nr <- nrow(pop_mat); nc <- ncol(pop_mat)
for (k in seq_len(nrow(cities))) {
    ii <- max(1, cities$i[k] - 15):min(nr, cities$i[k] + 15)
    jj <- max(1, cities$j_north[k] - 15):min(nc, cities$j_north[k] + 15)
    sub <- pop_mat[ii, jj]
    sub[is.na(sub)] <- -1
    p <- which(sub == max(sub), arr.ind = TRUE)[1, ]
    i <- ii[p[1]]; j <- jj[p[2]]; v <- pop_mat[i, j]
    s <- rgl::rgl.user2window(i - nr / 2, v / zscale, j)
    cities$px[k] <- s[1]; cities$py[k] <- 1 - s[2]; cities$peak[k] <- v
}
write.csv(cities[, c("name", "px", "py", "peak")], "labels.csv", row.names = FALSE)
print(cities[, c("name", "px", "py", "peak")])

if (mode == "test") {
    rayshader::render_snapshot("render_test.png")
} else {
    rayshader::render_highquality(
        filename = Sys.getenv("OUT", "sweden_raw.png"), preview = FALSE, light = TRUE,
        lightdirection = as.numeric(Sys.getenv("LDIR", "200")), lightaltitude = as.numeric(Sys.getenv("LALT", "55")),
        lightintensity = as.numeric(Sys.getenv("LI", "600")), lightsize = if (nzchar(Sys.getenv("LSIZE"))) as.numeric(Sys.getenv("LSIZE")) else NULL,
        ground_material = rayrender::diffuse(color = "#fcf5f1"),
        interactive = FALSE, width = W, height = H,
        samples = as.numeric(Sys.getenv("SAMPLES", "80"))
    )
}
rgl::close3d()
