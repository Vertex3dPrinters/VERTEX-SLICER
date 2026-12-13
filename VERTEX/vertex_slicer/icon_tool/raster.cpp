#define NANOSVG_IMPLEMENTATION
#define NANOSVGRAST_IMPLEMENTATION
#include <nanosvg/nanosvg.h>
#include <nanosvg/nanosvgrast.h>
#include <stdio.h>
#include <stdlib.h>

int main(int argc, char** argv) {
    if (argc != 2 && argc != 4) return 1;
    NSVGimage* image = nsvgParseFromFile(argv[1], "px", 96);
    if (!image) return 2;
    if (argc == 2) {
        float a=1e9f,b=1e9f,c=-1e9f,d=-1e9f;
        for (NSVGshape* s=image->shapes;s;s=s->next) {
            if(s->bounds[0]<a)a=s->bounds[0];if(s->bounds[1]<b)b=s->bounds[1];
            if(s->bounds[2]>c)c=s->bounds[2];if(s->bounds[3]>d)d=s->bounds[3];
        }
        printf("%f %f %f %f",a,b,c,d);nsvgDelete(image);return 0;
    }
    int size=atoi(argv[2]);if(size<16 || size>512)return 3;
    unsigned char* pixels=(unsigned char*)calloc(size*size,4);
    NSVGrasterizer* raster=nsvgCreateRasterizer();
    nsvgRasterize(raster,image,0,0,size/image->width,pixels,size,size,size*4);
    FILE* file=fopen(argv[3],"wb");if(!file)return 4;
    fwrite(pixels,4,size*size,file);fclose(file);
    nsvgDeleteRasterizer(raster);nsvgDelete(image);free(pixels);return 0;
}
