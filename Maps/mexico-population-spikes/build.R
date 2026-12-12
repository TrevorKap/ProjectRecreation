#######################################################
#  Mexico population spikes (Kontur Population 2022)
#  Adapted from ../09-URBAN-RURAL-china-population-spikes
#  Usage: Rscript build.R          -> preview.png + cities.csv (fast)
#         Rscript build.R hq       -> render.png (path traced, slow)
#######################################################
libs <- c("sf", "stars", "rayshader", "giscoR")
invisible(lapply(libs, library, character.only = TRUE))
sf::sf_use_s2(FALSE)
args <- commandArgs(trailingOnly = TRUE)
hq <- any(c("hq", "test") %in% args)
k <- if ("test" %in% args) 0.5 else 3  # output scale vs window; test = quick look

crs <- "+proj=laea +lat_0=23.5 +lon_0=-102 +datum=WGS84 +units=m +no_defs"
cache <- "pop_mat_cache.rds"

if (!file.exists(cache)) {
    pop_sf <- sf::st_read("mx.gpkg") |> sf::st_transform(crs)
    bb <- sf::st_bbox(pop_sf)
    ratio <- (bb[["xmax"]] - bb[["xmin"]]) / (bb[["ymax"]] - bb[["ymin"]])
    size <- 3000
    nx <- if (ratio > 1) size else round(size * ratio)
    ny <- if (ratio > 1) round(size / ratio) else size
    pop_rast <- stars::st_rasterize(pop_sf["population"], nx = nx, ny = ny)

    # Fill empty desert/mountain cells inside Mexico with 0 so the mesh
    # stays a solid silhouette (same fix as the China map).
    blank <- pop_rast
    blank[[1]][] <- NA_real_
    mx <- giscoR::gisco_get_countries(country = "MX", resolution = "01") |>
        sf::st_transform(crs)
    mask <- stars::st_rasterize(sf::st_sf(value = 1, geometry = sf::st_geometry(mx)),
                                template = blank)
    pop_mat <- rayshader::raster_to_matrix(as(pop_rast, "Raster"))
    mask_mat <- rayshader::raster_to_matrix(as(mask, "Raster"))
    pop_mat[is.na(pop_mat) & !is.na(mask_mat)] <- 0
    saveRDS(list(pop_mat = pop_mat, bb = sf::st_bbox(pop_rast)), cache)
}
cached <- readRDS(cache)
pop_mat <- cached$pop_mat
bb <- cached$bb
# A few hundred hexes in new housing tracts (Garcia NL, Tlajomulco, Tecamac)
# reach ~40k people, taller than central Mexico City. Cap the height so a
# handful of needles don't read as the biggest city (~150 of 464k hexes).
pop_mat <- pmin(pop_mat, 25000)
cat("matrix", dim(pop_mat), "max pop", max(pop_mat, na.rm = TRUE), "\n")

# Near-white lavender floor rising through lilac and pink to deep rose tips.
# Color follows sqrt(population) so mid-size towns pick up lilac, not just
# the megacity cores; height stays linear.
cols <- c("#ebe5f5", "#d6c6ec", "#eaa2cd", "#e0559a", "#a3165a")
texture <- grDevices::colorRampPalette(cols)(256)

zscale <- max(pop_mat, na.rm = TRUE) / (0.13 * nrow(pop_mat))
win <- c(1500, 1000)

sqrt(pop_mat) |>
    rayshader::height_shade(texture = texture) |>
    rayshader::plot_3d(
        heightmap = pop_mat, solid = FALSE, soliddepth = 0, zscale = zscale,
        shadowdepth = 0, windowsize = win, background = "#fbf6f3",
        phi = 50, theta = 0, zoom = .54
    )
rayshader::render_camera(phi = 50, theta = 0, zoom = .54)

# City anchors -> window fractions (same math as rayshader::render_label)
cities <- read.csv(text = "name,lon,lat
CIUDAD DE MÉXICO,-99.133,19.433
GUADALAJARA,-103.35,20.67
MONTERREY,-100.31,25.67
PUEBLA,-98.20,19.04
TIJUANA,-117.04,32.53
LEÓN,-101.68,21.12
CIUDAD JUÁREZ,-106.44,31.69
MÉRIDA,-89.62,20.97
CANCÚN,-86.85,21.16
HERMOSILLO,-110.96,29.07
CULIACÁN,-107.39,24.80
CHIHUAHUA,-106.09,28.63
TORREÓN,-103.41,25.54
VERACRUZ,-96.13,19.17
OAXACA,-96.73,17.07
ACAPULCO,-99.88,16.85", encoding = "UTF-8")
pts <- sf::st_coordinates(sf::st_transform(
    sf::st_as_sf(cities, coords = c("lon", "lat"), crs = 4326), crs))
nr <- nrow(pop_mat); nc <- ncol(pop_mat)
x <- (pts[, 1] - bb[["xmin"]]) / (bb[["xmax"]] - bb[["xmin"]]) * nr - nr / 2
z <- nc - (pts[, 2] - bb[["ymin"]]) / (bb[["ymax"]] - bb[["ymin"]]) * nc - nc / 2
w <- rgl::rgl.user2window(x, 0, z)
cities$fx <- w[, 1]
cities$fy <- 1 - w[, 2]
write.csv(cities, "cities.csv", row.names = FALSE, fileEncoding = "UTF-8")

if (!hq) {
    rayshader::render_snapshot("preview.png")
} else {
    rayshader::render_highquality(
        filename = if (k < 1) "test.png" else "render.png",
        preview = FALSE, interactive = FALSE,
        # white sky does most of the lighting (soft contact shadows, even
        # ground); a weak high sun adds direction to the spikes
        light = TRUE, lightdirection = 300, lightaltitude = 65, lightintensity = 160,
        ambient_light = TRUE, backgroundhigh = "#a8a8a8", backgroundlow = "#a8a8a8",
        samples = if (k < 1) 32 else 96, width = win[1] * k, height = win[2] * k,
        ground_material = rayrender::diffuse(color = "#f7ece4")
    )
}
rgl::close3d()
