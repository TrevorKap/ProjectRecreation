################################################################################
#                 Crisp topographic map of Southeast Asia
#                 adapted from Milos Popovic (2022/05/14)
################################################################################

windowsFonts(georg = windowsFont('Georgia'))

libs <- c("elevatr", "terra", "tidyverse", "sf", "giscoR", "marmap")
installed_libs <- libs %in% rownames(installed.packages())
if (any(installed_libs == F)) install.packages(libs[!installed_libs])
invisible(lapply(libs, library, character.only = T))

crsLONGLAT <- "+proj=longlat +datum=WGS84 +no_defs"

# 1. REGION SHAPE

region_sf <- giscoR::gisco_get_countries(
    resolution = "10",
    country = c("BRN", "KHM", "IDN", "LAO", "MYS",
                "MMR", "PHL", "SGP", "THA", "TLS", "VNM")
) |>
    sf::st_transform(crs = crsLONGLAT)

# context countries around the region, drawn in gray underneath

neighbors_sf <- giscoR::gisco_get_countries(resolution = "10") |>
    sf::st_transform(crs = crsLONGLAT)

bbox <- sf::st_bbox(region_sf)
pad <- 3

# 2. ELEVATION DATA
# z=9 (as in the Italy original) is far too much data for an 11-country
# archipelago region and will crash R — z=6 keeps it manageable.
# Raise/lower if you have the RAM or want more/less detail.

region_elevation_df <- elevatr::get_elev_raster(
        locations = region_sf,
        z = 6,
        clip = "locations"
    ) |>
    as.data.frame(xy = T) |>
    na.omit()
colnames(region_elevation_df)[3] <- "elevation"

# 3. MAP

region_map <- ggplot() +
    geom_sf(data = neighbors_sf, fill = "grey80", color = "grey65", linewidth = 0.1) +
    geom_tile(data = region_elevation_df, aes(x = x, y = y, fill = elevation)) +
    scale_fill_etopo() +
    coord_sf(crs = crsLONGLAT,
             xlim = c(bbox["xmin"] - pad, bbox["xmax"] + pad),
             ylim = c(bbox["ymin"] - pad, bbox["ymax"] + pad),
             expand = FALSE) +
    theme_minimal() +
    theme(text = element_text(family = "georg", color = "#22211d"),
          axis.line = element_blank(),
          axis.text.x = element_blank(),
          axis.text.y = element_blank(),
          axis.ticks = element_blank(),
          axis.title.x = element_blank(),
          axis.title.y = element_blank(),
          legend.position = "none",
          panel.grid.major = element_line(color = "white", size = 0.2),
          panel.grid.minor = element_blank(),
          plot.title = element_text(size = 16, color = "grey20", hjust = 0.5),
          plot.caption = element_text(size = 8, color = "grey70", hjust = .15, vjust = 5),
          plot.margin = unit(c(t = 0.5, r = 0.5, b = 0.5, l = 0.5), "lines"),
          plot.background = element_rect(fill = "white", color = NA),
          panel.background = element_rect(fill = "#cfe3ec", color = NA),
          panel.border = element_blank()) +
    labs(x = "", y = NULL,
         title = "Topographic map of SOUTHEAST ASIA",
         subtitle = "",
         caption = "adapted from Milos Popovic (https://milospopovic.net)")

ggsave(filename = "southeast_asia_topo_map.png", width = 10, height = 8.5,
       dpi = 600, device = 'png', region_map)
