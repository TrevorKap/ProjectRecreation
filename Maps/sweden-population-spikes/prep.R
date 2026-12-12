# Stage 1: Kontur 400 m population hexes -> height matrix for Sweden.
# Adapted from 09-URBAN-RURAL-china-population-spikes (Milos Popovic's spike-map recipe).
# Output: pop_mat.rds (matrix + city cells). Run once; render.R reads the cache.

suppressMessages(lapply(c("sf", "stars", "dplyr", "giscoR", "rayshader"), library, character.only = TRUE))
sf::sf_use_s2(FALSE)

crs <- "+proj=laea +lat_0=62 +lon_0=16 +x_0=0 +y_0=0 +datum=WGS84 +units=m +no_defs"
size <- 3000

if (!file.exists("se.gpkg")) { # Kontur 400 m hexes, ~16 MB download
    if (!file.exists("se.gpkg.gz")) download.file("https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/kontur_population_SE_20220630.gpkg.gz", "se.gpkg.gz", mode = "wb")
    R.utils::gunzip("se.gpkg.gz", remove = FALSE)
}
pop_sf <- sf::st_read("se.gpkg", quiet = TRUE) |> sf::st_transform(crs)
bb <- sf::st_bbox(pop_sf)
w <- bb[["xmax"]] - bb[["xmin"]]
h <- bb[["ymax"]] - bb[["ymin"]]
nx <- round(size * min(1, w / h))
ny <- round(size * min(1, h / w))

pop_rast <- stars::st_rasterize(pop_sf |> dplyr::select(population, geom), nx = nx, ny = ny)
pop_mat <- pop_rast |> as("Raster") |> rayshader::raster_to_matrix()

# Fill empty land with 0 (so the mesh is a solid country, not scattered spikes);
# sea stays NA. Kontur has no hexes over unpopulated fjäll, forest and lakes.
sweden <- giscoR::gisco_get_countries(country = "SE", resolution = "01") |> sf::st_transform(crs)
blank <- pop_rast["population"]
blank[[1]][] <- NA_real_
mask <- stars::st_rasterize(sf::st_sf(value = 1, geometry = sf::st_geometry(sweden)), template = blank) |>
    as("Raster") |> rayshader::raster_to_matrix()
pop_mat[is.na(pop_mat) & !is.na(mask)] <- 0

# City -> matrix cell (row i = west-east, col j = as raster_to_matrix orients it)
cities <- data.frame(
    name = c("STOCKHOLM", "GÖTEBORG", "MALMÖ", "SUNDSVALL", "UMEÅ", "LULEÅ"),
    lon = c(18.07, 11.97, 13.00, 17.31, 20.26, 22.15),
    lat = c(59.33, 57.71, 55.60, 62.39, 63.83, 65.58)
)
pts <- sf::st_as_sf(cities, coords = c("lon", "lat"), crs = 4326) |> sf::st_transform(crs) |> sf::st_coordinates()
cities$i <- round((pts[, 1] - bb[["xmin"]]) / w * (nrow(pop_mat) - 1)) + 1
cities$j_north <- round((bb[["ymax"]] - pts[, 2]) / h * (ncol(pop_mat) - 1)) + 1 # col 1 = north?
cities$j_south <- ncol(pop_mat) + 1 - cities$j_north                              # col 1 = south?
for (k in seq_len(nrow(cities))) {
    r <- -15:15
    ii <- pmin(pmax(cities$i[k] + r, 1), nrow(pop_mat))
    cities$peak_north[k] <- max(pop_mat[ii, pmin(pmax(cities$j_north[k] + r, 1), ncol(pop_mat))], na.rm = TRUE)
    cities$peak_south[k] <- max(pop_mat[ii, pmin(pmax(cities$j_south[k] + r, 1), ncol(pop_mat))], na.rm = TRUE)
}
print(cities)
print(dim(pop_mat)); print(summary(as.vector(pop_mat)))
saveRDS(list(pop_mat = pop_mat, cities = cities), "pop_mat.rds")
