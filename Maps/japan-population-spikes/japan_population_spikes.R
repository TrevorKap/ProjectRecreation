#######################################################
#  Japan population density spikes (rayshader)
#  Adapted from ../09-URBAN-RURAL-china-population-spikes
#  Data: Kontur Population 2022 (H3 hexagons, ~0.7 km2)
#  Run from this folder:  Rscript japan_population_spikes.R
#######################################################

libs <- c("sf", "stars", "rayshader", "rayrender", "giscoR", "rgl", "jsonlite")
invisible(lapply(libs, library, character.only = TRUE))
sf::sf_use_s2(FALSE)

crs_laea <- "+proj=laea +lat_0=36 +lon_0=137 +datum=WGS84 +units=m +no_defs"
cream <- "#fbf6f2"

# Main islands + Okinawa; drops Ogasawara and the far Pacific outliers,
# which would otherwise stretch the frame for a few specks.
keep_lonlat <- function(sf_obj) {
    ll <- sf::st_coordinates(sf::st_centroid(sf::st_transform(sf::st_geometry(sf_obj), 4326)))
    ll[, 1] >= 127 & ll[, 1] <= 146.2 & ll[, 2] >= 25.9 & ll[, 2] <= 45.7 &
        !(ll[, 1] > 139.5 & ll[, 2] < 33)
}

cache <- "japan_pop_mat_cache.rds"
if (file.exists(cache)) {
    cached <- readRDS(cache)
    list2env(cached, environment())
} else {
    if (!file.exists("japan-population.gpkg")) {
        download.file(
            "https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/kontur_population_JP_20220630.gpkg.gz",
            "japan-population.gpkg.gz", mode = "wb"
        )
        R.utils::gunzip("japan-population.gpkg.gz", remove = FALSE)
    }
    pop_sf <- sf::st_read("japan-population.gpkg", quiet = TRUE)
    pop_sf <- pop_sf[keep_lonlat(pop_sf), ] |> sf::st_transform(crs_laea)

    bb <- sf::st_bbox(pop_sf)
    size <- 3000
    ratio <- (bb$xmax - bb$xmin) / (bb$ymax - bb$ymin)
    width <- round(if (ratio > 1) size else size * ratio)
    height <- round(if (ratio > 1) size / ratio else size)

    pop_rast <- stars::st_rasterize(pop_sf["population"], nx = width, ny = height)
    pop_mat <- rayshader::raster_to_matrix(as(pop_rast, "Raster"))

    # Fill land with no Kontur hexes (mountains) with a 0 baseline so the
    # mesh is one solid silhouette; sea stays NA (transparent).
    jp <- giscoR::gisco_get_countries(country = "JP", resolution = "01") |>
        sf::st_cast("POLYGON")
    jp <- jp[keep_lonlat(jp), ] |> sf::st_transform(crs_laea)
    blank <- pop_rast["population"]
    blank[[1]][] <- NA_real_
    mask <- stars::st_rasterize(sf::st_sf(value = 1, geometry = sf::st_geometry(jp)), template = blank)
    mask_mat <- rayshader::raster_to_matrix(as(mask, "Raster"))
    pop_mat[is.na(pop_mat) & !is.na(mask_mat)] <- 0

    ext <- as.vector(bb)[c(1, 3, 2, 4)] # xmin xmax ymin ymax
    cached <- list(pop_mat = pop_mat, width = width, height = height, ext = ext)
    saveRDS(cached, cache)
    list2env(cached, environment())
}
# Reclaimed bay land (Tokyo/Osaka) is missing from the GISCO coastline, so
# populated cells there sit alone among NA and mesh into broken slivers.
# Grow a 0 baseline two cells out from any data to close those gaps.
for (pass in 1:2) {
    nr <- nrow(pop_mat); nc <- ncol(pop_mat)
    pad <- matrix(NA, nr + 2, nc + 2); pad[2:(nr + 1), 2:(nc + 1)] <- pop_mat
    near <- matrix(FALSE, nr, nc)
    for (dx in -1:1) for (dy in -1:1) near <- near | !is.na(pad[2:(nr + 1) + dx, 2:(nc + 1) + dy])
    pop_mat[is.na(pop_mat) & near] <- 0
}
# Kontur has an isolated 19,076-person hex on the Yumigahama peninsula
# (133.23E 35.54N), Shinjuku-level among 1-3k neighbors: a misallocated
# census mesh. Clip any cell over 4x the max of its surrounding ring.
for (k in which(pop_mat > 5000)) {
    i <- (k - 1) %% nrow(pop_mat) + 1; j <- (k - 1) %/% nrow(pop_mat) + 1
    ri <- max(1, i - 6):min(nrow(pop_mat), i + 6); rj <- max(1, j - 6):min(ncol(pop_mat), j + 6)
    ring <- pop_mat[ri, rj]
    ring[abs(ri - i) <= 2, abs(rj - j) <= 2] <- NA
    rmax <- max(ring, na.rm = TRUE)
    if (pop_mat[i, j] > 4 * rmax) {
        cat("clipped outlier", pop_mat[i, j], "->", rmax, "\n")
        core <- pop_mat[pmax(1, i - 2):pmin(nrow(pop_mat), i + 2), pmax(1, j - 2):pmin(ncol(pop_mat), j + 2)]
        pop_mat[pmax(1, i - 2):pmin(nrow(pop_mat), i + 2), pmax(1, j - 2):pmin(ncol(pop_mat), j + 2)] <- pmin(core, rmax)
    }
}
cat("matrix", dim(pop_mat), "max", max(pop_mat, na.rm = TRUE), "\n")

# Lavender-white plain rising through pink to a dark plum core. Color on
# sqrt(pop) so mid-size towns pick up pink, height stays linear.
cols <- c("#ece2ec", "#e2c3db", "#d892bb", "#c4507f", "#82194a", "#2a0d2b")
texture <- grDevices::colorRampPalette(cols)(256)
shade <- rayshader::height_shade(sqrt(pop_mat), texture = texture)

zscale <- max(pop_mat, na.rm = TRUE) / (0.30 * max(dim(pop_mat)))
win <- round(c(1000, 1000 * height / width))

shade |>
    rayshader::plot_3d(
        heightmap = pop_mat, solid = FALSE, soliddepth = 0,
        zscale = zscale, shadow = FALSE,
        windowsize = win, background = cream
    )
cam <- list(phi = 40, theta = 0, zoom = 0.68)
rayshader::render_camera(phi = cam$phi, theta = cam$theta, zoom = cam$zoom)

# Screen positions for labels: drop an rgl label line from each place's
# local peak, read its top vertex back, project to window coords.
places <- read.csv("places.csv")
xy <- sf::st_coordinates(sf::st_transform(
    sf::st_as_sf(places, coords = c("lon", "lat"), crs = 4326), crs_laea
))
out_w <- 3000
out_h <- round(out_w * win[2] / win[1])
peak_at <- function(px, py, r = 6) {
    i <- round((px - ext[1]) / (ext[2] - ext[1]) * nrow(pop_mat))
    j <- round((ext[4] - py) / (ext[4] - ext[3]) * ncol(pop_mat))
    v <- pop_mat[max(1, i - r):min(nrow(pop_mat), i + r), max(1, j - r):min(ncol(pop_mat), j + r)]
    if (all(is.na(v))) 0 else max(v, na.rm = TRUE)
}
places$sx <- NA_real_
places$sy <- NA_real_
for (k in seq_len(nrow(places))) {
    alt <- if (places$kind[k] == "city") peak_at(xy[k, 1], xy[k, 2]) else 0
    # same scene convention rayshader::render_label uses
    gx <- (xy[k, 1] - ext[1]) / (ext[2] - ext[1]) * nrow(pop_mat) - nrow(pop_mat) / 2
    gy <- ncol(pop_mat) / 2 - (xy[k, 2] - ext[3]) / (ext[4] - ext[3]) * ncol(pop_mat)
    w <- rgl::rgl.user2window(gx, alt / zscale, gy)
    places$sx[k] <- w[1] * out_w
    places$sy[k] <- (1 - w[2]) * out_h
}
write.csv(places, "label_positions.csv", row.names = FALSE)

rayshader::render_highquality(
    filename = "japan_population_raw.png",
    samples = 256,
    light = TRUE, lightdirection = 290, lightaltitude = 35,
    lightintensity = 900, lightsize = 400,
    ground_material = rayrender::diffuse(color = cream),
    ambient_light = TRUE, backgroundhigh = "#bdb4ba", backgroundlow = "#bdb4ba",
    interactive = FALSE, preview = FALSE,
    width = out_w, height = out_h
)
rgl::close3d()
cat("rendered\n")
