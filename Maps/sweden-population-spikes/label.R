# Stage 3: crop to 4:5 and add title, city labels and credit.
# usage: Rscript label.R in.png out.png   (in.png = post.py output; labels.csv from render.R)
args <- commandArgs(TRUE)
suppressMessages(lapply(c("ggplot2", "showtext", "sysfonts", "magick"), library, character.only = TRUE))
sysfonts::font_add_google("Bodoni Moda", "serif_l", regular.wt = 400)
showtext::showtext_auto(); showtext::showtext_opts(dpi = 300)

dy <- as.numeric(Sys.getenv("DY", "-0.306")) # rgl projection offset measured against the render
x0 <- 0.15; y0 <- 0.15                       # crop away empty top/left paper

img <- magick::image_read(args[1])
w0 <- magick::image_info(img)$width; h0 <- magick::image_info(img)$height
w <- round(w0 * (1 - x0)); h <- round(h0 * (1 - y0))
img <- magick::image_crop(img, sprintf("%dx%d+%d+%d", w, h, round(w0 * x0), round(h0 * y0)))

labs <- read.csv("labels.csv", fileEncoding = "UTF-8")
labs$name <- c("STOCKHOLM", "GOTHENBURG", "MALMÖ", "SUNDSVALL", "UMEÅ", "LULEÅ")
labs$x <- (labs$px - x0) / (1 - x0) * w
labs$y <- (1 - (labs$py + dy - y0) / (1 - y0)) * h # ggplot y runs bottom-up
# Above the tip for Stockholm and Gothenburg, to the sea side for Umeå and Luleå.
# Malmö reads to the right and Sundsvall to the left: the other way, their text
# crosses the Gothenburg needle and the Stockholm spike.
labs$hjust <- c(0.5, 0.5, 0, 1, 0, 0)
labs$vjust <- c(0, 0, 0.5, 0.5, 0.5, 0.5)
labs$x <- labs$x + c(0, 0, 0.012, -0.012, 0.012, 0.012) * w
labs$y <- labs$y + c(0.012, 0.012, 0, 0, 0, 0) * h

dark <- "#2b2b33"
mm <- function(px) px / (2.845 * 300 / 72) # pixel font size -> ggplot mm size
p <- ggplot2::ggplot() + ggplot2::xlim(0, w) + ggplot2::ylim(0, h) +
    ggplot2::geom_text(data = labs, ggplot2::aes(x, y, label = name, hjust = hjust, vjust = vjust),
        family = "serif_l", size = mm(0.0125 * h), color = dark) +
    ggplot2::annotate("text", x = 0.94 * w, y = 0.905 * h, label = "SWEDEN", hjust = 1,
        family = "serif_l", size = mm(0.075 * h), color = dark) +
    ggplot2::annotate("text", x = 0.94 * w, y = 0.958 * h, label = "POPULATION DENSITY MAP", hjust = 1,
        family = "serif_l", size = mm(0.0115 * h), color = dark) +
    ggplot2::annotate("text", x = 0.05 * w, y = 0.045 * h, hjust = 0, vjust = 0, lineheight = 1.5,
        label = "VISUALIZED IN R WITH RAYSHADER\nKONTUR POPULATION 2022",
        family = "serif_l", size = mm(0.0095 * h), color = dark) +
    ggplot2::theme_void() + ggplot2::coord_cartesian(expand = FALSE)
tmp <- tempfile(fileext = ".png")
ggplot2::ggsave(tmp, p, width = w / 300, height = h / 300, dpi = 300, bg = "transparent", limitsize = FALSE)
ov <- magick::image_read(tmp) |> magick::image_scale(paste0(w, "x", h, "!"))
magick::image_write(magick::image_composite(img, ov, operator = "over"), args[2])
