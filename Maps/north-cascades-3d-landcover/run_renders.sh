R="/c/Program Files/R/R-4.4.0/bin/Rscript.exe"
for t in sat class; do "$R" render.R $t cache/final_$t.png 2400 96 -15 38 0.42 3 > cache/log_$t.txt 2>&1; done
echo finished > cache/renders_done.txt
