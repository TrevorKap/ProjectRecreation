# 1. LIBRARIES
#-------------

options(repos = c(CRAN = "https://cloud.r-project.org"))
options(HTTPUserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
install.packages("pacman")
pacman::p_load(
    terra,
    sf,
    geodata,
    rayshader,
    elevatr,
    tidyverse
)

sessionInfo()

crs_country <-
    "+proj=laea +lat_0=52 +lon_0=10 +x_0=4321000 +y_0=3210000 +datum=WGS84 +units=m +no_defs"

# 2. COUNTRY BORDERS
#-------------------

get_country_admin1 <- function() {
    main_path <- getwd()
    country_admin1 <- geodata::gadm(
        country = "DEU",
        level = 1,
        path = main_path
    ) |>
        sf::st_as_sf()

    return(country_admin1)
}

country_admin1 <- get_country_admin1()

country_sf <- country_admin1 |>
    sf::st_as_sf() |>
    sf::st_union()

plot(sf::st_geometry(country_sf))

# 3. DOWNLOAD RIVERS
#-------------------

url <- "https://data.hydrosheds.org/file/HydroRIVERS/HydroRIVERS_v10_eu_shp.zip"
destfile <- basename(url)

if (!file.exists(destfile)) {
    download.file(
        url = url,
        destfile = destfile,
        mode = "wb",
        method = "libcurl"
    )
}

unzip(destfile)

# 4. LOAD RIVERS
#---------------

filename <- list.files(
    path = "HydroRIVERS_v10_eu_shp",
    pattern = ".shp",
    full.names = TRUE
)

country_bbox <- sf::st_bbox(country_sf)
print(country_bbox)

bbox_wkt <- "POLYGON((
    5.8 47.2,
    5.8 55.1,
    15.1 55.1,
    15.1 47.2,
    5.8 47.2
))
"

country_rivers <- sf::st_read(
    filename,
    wkt_filter = bbox_wkt
) |>
    sf::st_intersection(country_sf) |>
    sf::st_collection_extract("LINESTRING") |>
    sf::st_cast("MULTILINESTRING") |>
    sf::st_cast("LINESTRING")

sort(
    unique(
        country_rivers$ORD_FLOW
    )
)

# Sea each river drains to, from the end point of its MAIN_RIV terminal reach.
# Rule: Black Sea east of 25E, Baltic on the coast east of 9.5E or beyond 12E.
sea_file <- "sea_lookup.csv"
if (!file.exists(sea_file)) {
    ids <- unique(country_rivers$MAIN_RIV)
    term <- sf::st_read(
        filename,
        query = sprintf(
            "SELECT HYRIV_ID FROM HydroRIVERS_v10_eu WHERE HYRIV_ID IN (%s)",
            paste(ids, collapse = ",")
        )
    )
    ends <- t(sapply(
        sf::st_geometry(term),
        function(g) tail(sf::st_coordinates(g)[, 1:2], 1)
    ))
    term$lon <- ends[, 1]
    term$lat <- ends[, 2]
    term$sea <- ifelse(
        term$lon > 25, "Black Sea",
        ifelse(
            (term$lat >= 53.85 & term$lon >= 9.5) | term$lon >= 12,
            "Baltic Sea", "North Sea"
        )
    )
    write.csv(
        sf::st_drop_geometry(term)[, c("HYRIV_ID", "lon", "lat", "sea")],
        sea_file, row.names = FALSE
    )
}
sea_lookup <- read.csv(sea_file)

country_river_width <-
country_rivers |>
    dplyr::mutate(
        sea = sea_lookup$sea[match(MAIN_RIV, sea_lookup$HYRIV_ID)],
        width = as.numeric(
            ORD_FLOW
        ),
        width = dplyr::case_when(
            width == 3 ~ 16,
            width == 4 ~ 18,
            width == 5 ~ 12,
            width == 6 ~ 7,
            width == 7 ~ 4.5,
            width == 8 ~ 2.5,
            TRUE ~ 0
        )
    ) |>
    sf::st_as_sf() |>
    sf::st_transform(
        crs = crs_country)

# 5. ELEVATION DATA
#-------------------

country_sf_poly <- sf::st_sf(geometry = country_sf)

elev <-
elevatr::get_elev_raster(
    locations = country_sf_poly,
    z = 7,
    clip = "locations"
)

elev_rast <- elev |>
    terra::rast() |>
    terra::project(
        crs_country
        )

elmat <-
rayshader::raster_to_matrix(
    elev_rast
)

# 6. RENDER SCENE
#----------------

sea_cols <- c(
    "North Sea" = "#1f9bf2",
    "Baltic Sea" = "#ff4f7b",
    "Black Sea" = "#ffa21f"
)

river_overlay <- function(sea) {
    x <- country_river_width[country_river_width$sea == sea, ]
    rayshader::generate_line_overlay(
        geometry = x,
        extent = elev_rast,
        heightmap = elmat,
        color = sea_cols[[sea]],
        linewidth = x$width,
        data_column_width = "width"
    )
}

elmat |>
    rayshader::height_shade(
        texture = colorRampPalette(
            c(
                "#5f8f5a",
                "#a5c48a",
                "#e9f0d6"
            )
        )(512)
    ) |>
    rayshader::add_overlay(river_overlay("North Sea"), alphalayer = 1) |>
    rayshader::add_overlay(river_overlay("Baltic Sea"), alphalayer = 1) |>
    rayshader::add_overlay(river_overlay("Black Sea"), alphalayer = 1) |>
    rayshader::plot_3d(
        elmat,
        zscale = 10,
        solid = FALSE,
        shadow = FALSE,
        background = "white",
        windowsize = c(
            600, 600
        ),
        zoom = .5,
        phi = 85,
        theta = 0
    )

phi <- as.numeric(Sys.getenv("PHI", "89"))
rayshader::render_camera(
    phi = phi,
    zoom = .75,
    theta = 0
)

# 7. RENDER OBJECT
#-----------------
u <- "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/4k/photo_studio_loft_hall_4k.hdr"
hdri_file <- basename(u)

if (!file.exists(hdri_file)) {
    download.file(
        url = u,
        destfile = hdri_file,
        mode = "wb",
        method = "libcurl"
    )
}

preview <- Sys.getenv("PREVIEW") == "1"
out_size <- if (preview) 900 else 2400
filename <- if (preview) sprintf("germany-preview-phi%d.png", phi) else "germany-river-elevation-v2.png"

start_time <- Sys.time()
rayshader::render_highquality(
    filename = filename,
    preview = FALSE,
    light = TRUE,
    lightdirection = 315,
    lightaltitude = 30,
    lightintensity = 600,
    environment_light = hdri_file,
    intensity_env = 0.7,
    transparent_background = TRUE,
    samples = if (preview) 64 else 128,
    interactive = FALSE,
    parallel = TRUE,
    width = out_size,
    height = out_size
)
end_time <- Sys.time()
end_time - start_time
