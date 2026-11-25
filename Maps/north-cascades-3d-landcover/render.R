suppressMessages({library(terra); library(rayshader); library(png)})
args <- commandArgs(TRUE); tex <- args[1]; out <- args[2]; wpx <- as.integer(args[3]); smp <- as.integer(args[4])
theta <- as.numeric(args[5]); phi <- as.numeric(args[6]); zoom <- as.numeric(args[7])
setwd("C:/Users/Owner/ClaudeProjects/30DayMappingChallenge2026/north-cascades-3d-landcover")
dem <- rast("cache/dem.tif"); msk <- rast("cache/mask.tif")
dem[msk == 0] <- NA
dem <- aggregate(dem, as.integer(args[8]), "mean", na.rm = FALSE)
el <- raster_to_matrix(dem)
img <- readPNG(paste0("cache/tex_", tex, "_a", args[8], ".png"))
hdr <- normalizePath("../bolivia-3d-landcover/air_museum_playground_4k.hdr")
base <- min(el, na.rm = TRUE); zs <- 20 * as.integer(args[8]) / 1.6
plot_3d(img, el, zscale = 20 * as.integer(args[8]) / 1.6, solid = TRUE, solidcolor = "#bdb3a6", solidlinecolor = "#bdb3a6",
        soliddepth = base - 200, shadow = FALSE, background = "white", windowsize = c(900, 800))
render_camera(theta = theta, phi = phi, zoom = zoom, fov = 20)
render_highquality(filename = out, lightdirection = 235, lightaltitude = 35, lightcolor = "white", lightintensity = 700,
                   environment_light = hdr, intensity_env = 0.7, rotate_env = 90,
                   transparent_background = TRUE,
                   width = wpx, height = round(wpx * 0.5), sample_method = "sobol_blue", min_variance = 0, samples = smp,
                   clamp_value = 10)
