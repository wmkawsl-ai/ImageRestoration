// StrokeStudy: contour fitting and re-inking from a single raster illustration.
#define NOMINMAX
#include <windows.h>
#include <gdiplus.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <vector>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <numeric>
#pragma comment(lib, "gdiplus.lib")
using namespace std;
namespace fs = std::filesystem;

struct RGB {
    float r=0,g=0,b=0;
    RGB operator+(RGB v) const {return {r+v.r,g+v.g,b+v.b};}
    RGB operator-(RGB v) const {return {r-v.r,g-v.g,b-v.b};}
    RGB operator*(float a) const {return {r*a,g*a,b*a};}
    float luma() const {return .299f*r+.587f*g+.114f*b;}
    float norm() const {return (r*r+g*g+b*b)/3;}
};
float clip(float v,float l=0,float h=1){return min(h,max(l,v));}
float sq(float x){return x*x;}
float smooth(float x){x=clip(x);return x*x*(3-2*x);}
RGB bound(RGB c){return {clip(c.r,0,255),clip(c.g,0,255),clip(c.b,0,255)};}
RGB gray(float l){return {l,l,l};}
template<typename T> T mix(T a,T b,float t){return a+(b-a)*t;}
template<typename T> struct Plane {
    int w,h;
    vector<T> v;
    Plane(int W,int H):w(W),h(H),v(size_t(w)*h){}
    T& operator()(int x,int y){return v[y*w+x];}
    T operator()(int x,int y) const {return v[y*w+x];}
    T edge(int x,int y) const {return (*this)(clamp(x,0,w-1),clamp(y,0,h-1));}
    T sample(float x,float y) const {
        int i=int(floor(x)),j=int(floor(y));
        return mix(mix(edge(i,j),edge(i+1,j),x-i),mix(edge(i,j+1),edge(i+1,j+1),x-i),y-j);
    }
    T axis(int u,int v,bool tr)const{return tr?edge(v,u):edge(u,v);}
};
using Image=Plane<RGB>;

Image readImage(const fs::path& path) {
    Gdiplus::Bitmap bmp(path.c_str());
    if(bmp.GetLastStatus()!=Gdiplus::Ok)throw runtime_error("Input could not be opened");
    int w=bmp.GetWidth(),h=bmp.GetHeight();
    if(int64_t(w)*h>90000000)throw runtime_error("Input too large for this build");
    Image ret(w,h);
    Gdiplus::Rect rect(0,0,w,h);Gdiplus::BitmapData data;
    if(bmp.LockBits(&rect,Gdiplus::ImageLockModeRead,PixelFormat24bppRGB,&data)!=Gdiplus::Ok)
        throw runtime_error("Image decode failed");
    for(int y=0;y<h;++y){
        BYTE* p=(BYTE*)data.Scan0+y*data.Stride;
        for(int x=0;x<w;++x,p+=3)ret(x,y)={float(p[2]),float(p[1]),float(p[0])};
    }
    bmp.UnlockBits(&data);return ret;
}
void writeImage(const Image& img,const fs::path& path) {
    if(fs::exists(path))throw runtime_error("Output file already exists");
    int stride=(3*img.w+3)&~3;
    vector<BYTE> raw(size_t(stride)*img.h);
    for(int y=0;y<img.h;++y){
        BYTE* p=&raw[stride*y];
        for(int x=0;x<img.w;++x,p+=3){
            RGB c=bound(img(x,y));p[2]=BYTE(c.r+.5f);p[1]=BYTE(c.g+.5f);p[0]=BYTE(c.b+.5f);
        }
    }
    Gdiplus::Bitmap bmp(img.w,img.h,stride,PixelFormat24bppRGB,raw.data());
    const CLSID png={0x557cf406,0x1a04,0x11d3,{0x9a,0x73,0,0,0xf8,0x1e,0xf3,0x2e}};
    if(bmp.Save(path.c_str(),&png)!=Gdiplus::Ok)throw runtime_error("PNG encode failed");
}

Image cleanPaper(const Image& src) {
    Image dst(src.w,src.h);
    #pragma omp parallel for
    for(int y=0;y<src.h;y++)for(int x=0;x<src.w;x++){
        RGB c=src(x,y),sum{};float total=0;
        for(int j=-2;j<=2;j++)for(int i=-2;i<=2;i++){
            RGB q=src.edge(x+i,y+j);
            float w=1/(1+.7f*(i*i+j*j)+sq((q-c).norm()/110.f));
            sum=sum+q*w;total+=w;
        }
        dst(x,y)=mix(c,sum*(1/total),.83f);
    }
    return dst;
}
RGB cubic(RGB a,RGB b,RGB c,RGB d,float t){
    return b+((c-a)+(a*2-b*5+c*4-d+(b*3-a-c*3+d)*t)*t)*(.5f*t);
}
RGB bicubic(const Image& a,float x,float y){
    int u=int(floor(x)),v=int(floor(y));RGB t[4];
    for(int j=0;j<4;j++)t[j]=cubic(a.edge(u-1,v+j-1),a.edge(u,v+j-1),a.edge(u+1,v+j-1),a.edge(u+2,v+j-1),x-u);
    return cubic(t[0],t[1],t[2],t[3],y-v);
}
Image enlarge(const Image& a,int k){
    Image dst(a.w*k,a.h*k);
    #pragma omp parallel for
    for(int y=0;y<dst.h;y++)for(int x=0;x<dst.w;x++){
        dst(x,y)=bound(bicubic(a,(x+.5f)/k-.5f,(y+.5f)/k-.5f));
    }
    return dst;
}
Image reduce(const Image& a,int k){
    Image dst(a.w/k,a.h/k);
    #pragma omp parallel for
    for(int y=0;y<dst.h;y++)for(int x=0;x<dst.w;x++){
        RGB s{};
        for(int j=0;j<k;j++)for(int i=0;i<k;i++)s=s+a(k*x+i,k*y+j);
        dst(x,y)=s*(1.f/(k*k));
    }
    return dst;
}

// Estimate a smooth tangent field on a half-pixel grid from the local structure tensor.
// RGB stores (xx-yy, 2xy, xx+yy).
Image field(const Image& img){
    Image tensor(img.w/2,img.h/2),tmp(tensor.w,tensor.h);
    #pragma omp parallel for
    for(int y=0;y<tensor.h;y++)for(int x=0;x<tensor.w;x++){
        int u=2*x,v=2*y;
        float dx=(img.edge(u+2,v)-img.edge(u-2,v)).luma();
        float dy=(img.edge(u,v+2)-img.edge(u,v-2)).luma();
        tensor(x,y)={dx*dx-dy*dy,2*dx*dy,dx*dx+dy*dy};
    }
    float kernel[]={1,.84f,.51f,.226f,.067f,.014f};
    for(int pass=0;pass<2;pass++){
        #pragma omp parallel for
        for(int y=0;y<tensor.h;y++)for(int x=0;x<tensor.w;x++){
            RGB sum{};
            for(int i=-5;i<=5;i++)sum=sum+tensor.edge(x+(pass?0:i),y+(pass?i:0))*kernel[abs(i)];
            tmp(x,y)=sum*.231f;
        }
        swap(tmp,tensor);
    }
    return tensor;
}
using Map=Plane<float>;
struct Normal {float x,y,q;};
Normal normal(const Image& t,int x,int y){
    RGB f=t.sample(x*.5f,y*.5f);
    float len=sqrtf(sq(f.r)+sq(f.g))+.00001f;
    return {sqrtf(max(0.f,.5f+.5f*f.r/len)),copysignf(sqrtf(max(0.f,.5f-.5f*f.r/len)),f.g),clip(len/(f.b+18))};
}
struct Sep {Image ink;Map alpha;};
int byteValue(float v){return int(clip(v+.5f,0,255));}
void saveInk(const Sep& lines,fs::path file){
    int w=lines.ink.w,h=lines.ink.h;
    vector<BYTE> buf(w*h*4);
    for(int i=0;i<w*h;i++){
        RGB c=lines.ink.v[i];int a=byteValue(lines.alpha.v[i]*255);
        if(!a)c={};
        buf[4*i]=byteValue(c.b);buf[4*i+1]=byteValue(c.g);buf[4*i+2]=byteValue(c.r);buf[4*i+3]=a;
    }
    Gdiplus::Bitmap bmp(w,h,w*4,PixelFormat32bppARGB,buf.data());
    const CLSID png={0x557cf406,0x1a04,0x11d3,{0x9a,0x73,0,0,0xf8,0x1e,0xf3,0x2e}};
    if(bmp.Save(file.c_str(),&png)!=Gdiplus::Ok)throw runtime_error("RGBA encode failed");
}

#include <iomanip>
#include <array>
#include <sstream>
#include <cstdint>
Sep readInk(fs::path path){
    Gdiplus::Bitmap bmp(path.c_str());
    int w=bmp.GetWidth(),h=bmp.GetHeight();
    if(!w||!h)throw runtime_error("Missing RGBA ink.png");
    Gdiplus::Rect rect(0,0,w,h);Gdiplus::BitmapData data;
    if(bmp.LockBits(&rect,Gdiplus::ImageLockModeRead,PixelFormat32bppARGB,&data)!=Gdiplus::Ok)
        throw runtime_error("Could not read layer");
    Sep z{Image(w,h),Map(w,h)};
    for(int y=0;y<h;y++){
        auto p=(BYTE*)data.Scan0+y*data.Stride;
        for(int x=0;x<w;x++,p+=4){
            z.ink(x,y)={float(p[2]),float(p[1]),float(p[0])};
            z.alpha(x,y)=p[3]/255.f;
        }
    }
    bmp.UnlockBits(&data);return z;
}
struct Rect{int x,y,w,h;};
const vector<Rect> areas={{231,468,174,98},{461,202,174,101},{622,410,174,102},{331,833,174,109},{394,1162,174,105}};
void compare(const Image& a,const Image& b,fs::path file,int mode=0){
    if(a.w!=3544||a.h!=7680)return;
    int H=-8;
    for(auto r:areas)H+=r.h*4+8;
    Image sheet(1400,H);
    fill(sheet.v.begin(),sheet.v.end(),gray(240));int top=0;
    for(auto r:areas){
        for(int y=0;y<r.h*4;y++)for(int x=0;x<r.w*4;x++){
            sheet(x,top+y)=a(4*r.x+x,4*r.y+y);
            sheet(x+704,top+y)=b(4*r.x+x,4*r.y+y);
        }
        top+=r.h*4+8;
    }
    writeImage(sheet,file);
}
