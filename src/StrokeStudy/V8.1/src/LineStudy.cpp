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

// A brush cross section is a flat strip with two softened boundaries.
// The two sides have independent paper colors. Input blur includes the pixel footprint.
float stepAt(float z){
    if(z<=-3.2f)return 0;
    if(z>=3.2f)return 1;
    float a=z*.8f*(1+.044f*z*z);
    return .5f+.5f*clip(a*(27+a*a)/(27+9*a*a),-1,1);
}
struct Knot {
    float u=0,r=0,q=0;
    RGB l{},ink{},right{};
    Knot operator+(const Knot& k)const{return {u+k.u,r+k.r,q+k.q,l+k.l,ink+k.ink,right+k.right};}
    Knot operator*(float t)const{return {u*t,r*t,q*t,l*t,ink*t,right*t};}
};
struct Path {
    int start,polarity;
    vector<Knot> points;
};
struct Hit {float u,r,score;int sign,idx;};

vector<Path> trace(const Plane<float>& y,bool tr){
    const int w=tr?y.h:y.w,h=tr?y.w:y.h;
    vector<Path> paths;vector<int> active;
    for(int v=0;v<h;v++){
        vector<Hit> hits;
        for(int i=2;i<w-2;i++){
            float a=y.axis(i-1,v,tr),b=y.axis(i,v,tr),c=y.axis(i+1,v,tr);
            int s=(b<a&&b<=c)?1:(b>a&&b>=c?-1:0);
            if(!s)continue;
            float l=0,r=0;
            for(int d=1;d<=5;d++){
                l=max(l,s*(y.axis(i-d,v,tr)-b));
                r=max(r,s*(y.axis(i+d,v,tr)-b));
            }
            if(min(l,r)<(s>0?10:17)||min(l,r)<max(l,r)*.17f)continue;
            auto half=[&](int dir,float h){
                float prev=0;
                for(int j=1;j<=5;++j){
                    float yy=s*(y.axis(i+dir*j,v,tr)-b);
                    if(yy>=h)return (j-1)+(h-prev)/(yy-prev);
                    prev=yy;
                }return 5.f;
            };
            float dl=half(-1,l*.5f),dr=half(1,r*.5f);
            float off=.5f*(a-c)/(a+c-2*b);
            float u=i+mix(off,.5f*(dr-dl),smooth((dr+dl-1.8f)/1.8f));
            if(dl+dr<=6.4f)hits.push_back({u,.5f*(dl+dr),min(l,r),s,-1});
        }
        for(int index:active){
            auto& pts=paths[index].points;
            Knot last=pts.back();
            float slope=pts.size()>1?last.u-pts[pts.size()-2].u:0;
            Hit* best=nullptr;float cost=1.8f;
            for(auto& e:hits){
                if(e.u>last.u+3)break;
                if(e.sign!=paths[index].polarity||e.idx!=-1||abs(e.u-last.u)>1.8f)continue;
                float score=abs(e.u-last.u-slope*.65f)+.42f*abs(e.r-last.r);
                if(score<cost){cost=score;best=&e;}
            }
            if(best)best->idx=index;
        }
        active.clear();
        for(auto& e:hits){
            if(e.idx==-1){e.idx=int(paths.size());paths.push_back({v,e.sign,{}});}
            paths[e.idx].points.push_back({e.u,e.r,e.score});active.push_back(e.idx);
        }
    }
    return paths;
}

Knot fit(const Image& src,bool tr,int v,Knot k,int pol,float slope){
    float inv=1/(.62f*sqrtf(1+sq(slope)));
    int il=int(floorf(k.u-k.r-.85f)),ir=int(ceilf(k.u+k.r+.85f));
    RGB l=src.axis(il,v,tr),r=src.axis(ir,v,tr);
    RGB middle=src.axis(int(k.u+.5f),v,tr);
    float contrast=min((l-middle).luma()*pol,(r-middle).luma()*pol);
    Knot best{k.u,k.r,0,l,middle,r};
    if(contrast<8)return best;
    float radius=sqrtf(max(.1f,sq(k.r)-sq(.52f/inv)));
    float bestCost=1.e9f;
    for(int i=-2;i<=2;i++)for(int j=-3;j<=3;j++){
        float u=k.u+.155f*i, width=max(.27f,radius+.15f*j);
        float bb=0,yy=0;RGB by{};
        for(int x=il;x<=ir;++x){
            float a=1-stepAt((x-u+width)*inv),b=stepAt((x-u-width)*inv),t=1-a-b;
            RGB residual=src.axis(x,v,tr)-(l*a+r*b);
            bb+=t*t;by=by+residual*t;yy+=residual.norm();
        }
        RGB ink=bound(by*(1/max(.001f,bb)));
        float change=(ink-middle).luma()*pol;
        if(change< -contrast*.84f)ink=mix(middle,ink,contrast*.84f/(-change));
        float mse=max(0.f,yy+bb*ink.norm()
                    -2*(by.r*ink.r+by.g*ink.g+by.b*ink.b)/3)/(ir-il+1);
        float cost=mse+sq(.014f*contrast)*(i*i+j*j);
        if(cost<bestCost){
            bestCost=cost;
            float q=smooth((contrast-8)/24)/(1+mse/sq(.125f*contrast+2.5f));
            best={u,width,q,l,ink,r};
        }
    }
    return best;
}
Knot spline(const Knot& a,const Knot& b,const Knot& c,const Knot& d,float t){
    float s=1-t;
    return (a*(s*s*s)+b*(4-6*t*t+3*t*t*t)+c*(4-6*s*s+3*s*s*s)+d*(t*t*t))*(1.f/6);
}
void paint(const Image& src,const Plane<float>& lum,Image& marks,Plane<float>& weights,bool tr,int k){
    auto paths=trace(lum,tr);
    int count=0;
    for(auto& path:paths){
        auto& pts=path.points;int n=int(pts.size());if(n<4)continue;
        auto at=[&](int j)->Knot{return pts[clamp(j,0,n-1)];};
        vector<Knot> refined(n);
        float peak=0;
        for(int i=0;i<n;i++){
            float slope=(at(i+2).u-at(i-2).u)/(min(i+2,n-1)-max(0,i-2));
            Knot p=fit(src,tr,path.start+i,pts[i],path.polarity,slope);
            p.q*=smooth((1.52f-abs(slope))/.71f)*smooth(min(i,n-1-i)/1.7f);
            if(path.polarity<0)p.q*=.78f;
            refined[i]=p;peak=max(peak,p.q);
        }
        if(peak<.06f)continue;
        ++count;
        pts.swap(refined);
        for(int y=k*path.start+k/2;y<k*(path.start+n-1)+k/2;y++){
            float v=(y+.5f)/k-.5f-path.start;
            int i=int(v);float t=v-i;
            Knot p=spline(at(i-1),at(i),at(i+1),at(i+2),t);
            if(p.q<.01f)continue;
            float slope=.5f*mix(at(i+1).u-at(i-1).u,at(i+2).u-at(i).u,t);
            float inv=1/(.235f*sqrtf(1+sq(slope)));
            int x0=max(0,int((p.u-p.r-1.2f)*k)),x1=min(tr?marks.h:marks.w,int((p.u+p.r+2.2f)*k));
            for(int x=x0;x<x1;x++){
                float d=(x+.5f)/k-.5f-p.u;
                float w=p.q*smooth((p.r+1.48f-abs(d))/1.23f);
                if(w<.01f)continue;
                int X=tr?y:x,Y=tr?x:y;
                float a=1-stepAt((d+p.r)*inv),b=stepAt((d-p.r)*inv);
                RGB c=p.l*a+p.right*b+p.ink*(1-a-b);
                float& prev=weights(X,Y);
                if(w<prev*.45f)continue;
                float blend=sq(w)/(sq(w)+sq(prev));
                marks(X,Y)=mix(marks(X,Y),c,blend);
                prev=max(prev,w);
            }
        }
    }
    printf("%d active stroke segments (%s scan)\n",count,tr?"vertical":"horizontal");
}
Image render(const Image& src,int k){
    Image base=enlarge(src,k);
    Plane<float> lum(src.w,src.h);
    for(size_t i=0;i<lum.v.size();i++)lum.v[i]=src.v[i].luma();
    Plane<float> weights(base.w,base.h);Image marks(base.w,base.h);
    for(bool tr:{false,true})paint(src,lum,marks,weights,tr,k);
    int covered=0;
    for(size_t i=0;i<base.v.size();i++){
        float w=weights.v[i];
        if(w>.1f)covered++;
        base.v[i]=mix(base.v[i],marks.v[i],w*.97f);
    }
    printf("Coverage at weight > 0.10: %.2f%%\n",100.*covered/base.v.size());
    return base;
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
Image finishLines(const Image& input){
    Image t=field(input);
    Image a=input,b(a.w,a.h);
    for(int pass=0;pass<6;pass++){
        if(pass==3||pass==4)t=field(a);
        #pragma omp parallel for
        for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
            RGB c=a(x,y);
            RGB f=t.sample(.5f*x,.5f*y);
            float len=sqrtf(f.r*f.r+f.g*f.g);
            float q=clip(len/(f.b+22));
            if(q<.07f){b(x,y)=c;continue;}
            float nx=sqrtf(max(0.f,.5f+.5f*f.r/len));
            float ny=copysignf(sqrtf(max(0.f,.5f-.5f*f.r/len)),f.g);
            if(pass!=3){
                RGB sum=c;float total=1;
                float step=pass<3?2.6f:1.8f;
                for(int j:{-2,-1,1,2}){
                    float d=j*step;
                    RGB guide=t.sample((x-ny*d*.5f)*.5f,(y+nx*d*.5f)*.5f);
                    float bend=clip(((nx*nx-ny*ny)*guide.g-2*nx*ny*guide.r)/max(1.f,guide.b),-.6f,.6f)*.5f;
                    RGB p=a.sample(x-(ny+nx*bend)*d,y+(nx-ny*bend)*d);
                    float w=(abs(j)>1?.58f:.88f)/(1+(p-c).norm()/(292+.38f*f.b));
                    sum=sum+p*w;total+=w;
                }
                b(x,y)=mix(c,sum*(1/total),smooth(q*1.65f)*.98f);
            }else{
                auto along=[&](float d){return a.sample(x+nx*d,y+ny*d);};
                RGB left=along(-4.5f),right=along(4.5f);
                float dl=(c-left).luma(),dr=(right-c).luma();
                float diff=abs(dl+dr),w=smooth((diff-5)/20)*smooth(q*1.55f);
                float scale=clip((dl-dr)*(dl+dr)/(sq(dl+dr)+10),-1,1);
                RGB moved=along(3.35f*scale);
                if(dl*dr<0)w=0;
                RGB z=mix(c,moved,w*.91f);
                float ridge=smooth((min(abs(dl),abs(dr))-3)/24)*q;
                if(dl*dr<0)z=bound(c+(c-(left+right)*.5f)*(.10f*ridge));
                b(x,y)=z;
            }
        }
        swap(a,b);
    }
    return a;
}
void correct(Image& fine,const Image& orig,const Image& paper,int k,float strength){
    Image residual=reduce(fine,k);
    double err=0;
    for(size_t i=0;i<residual.v.size();i++){
        RGB d=orig.v[i]-residual.v[i];err+=abs(d.r)+abs(d.g)+abs(d.b);
        residual.v[i]=mix(paper.v[i],orig.v[i],.36f)-residual.v[i];
    }
    printf("Downsample RGB MAE: %.4f / 255\n",err/(3.*orig.v.size()));
    if(strength<=0)return;
    #pragma omp parallel for
    for(int y=0;y<fine.h;y++)for(int x=0;x<fine.w;x++){
        RGB d=residual.sample((x+.5f)/k-.5f,(y+.5f)/k-.5f);
        fine(x,y)=bound(fine(x,y)+d*(strength/max(1.f,sqrtf(d.norm())/17)));
    }
}


// Version 2: contract soft transitions without moving the middle of the edge.
// Two radii distinguish a fine strand from a larger boundary. Relax the
// strongest changes at intersections, where a single tangent is ambiguous.
Image edgePass(const Image& a,float amount,int pass){
    Image t=field(a),b(a.w,a.h);
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        RGB p=a(x,y),f=t.sample(.5f*x,.5f*y);
        b(x,y)=p;
        if(f.b<14)continue;
        float len=sqrtf(f.r*f.r+f.g*f.g),q=clip(len/(f.b+18));
        float dx=(a.edge(x+1,y)-a.edge(x-1,y)).luma();
        float dy=(a.edge(x,y+1)-a.edge(x,y-1)).luma();
        // Reorient near corners with the pixel's own gradient.
        float g=.9f*(1-q);
        f.r+=g*(dx*dx-dy*dy);f.g+=g*2*dx*dy;
        len=sqrtf(f.r*f.r+f.g*f.g)+.00001f;
        float nx=sqrtf(max(0.f,.5f+.5f*f.r/len));
        float ny=copysignf(sqrtf(max(0.f,.5f-.5f*f.r/len)),f.g);
        float signal=smooth((sqrtf(f.b)-4)/16);
        float strength=amount*signal*(.43f+.57f*smooth(q*1.7f));
        auto along=[&](float d){return a.sample(x+nx*d,y+ny*d);};
        if(pass==1||pass==3){
            RGB sum=p;float total=1;
            for(int j:{-2,-1,1,2}){
                float d=j*(pass==1?2.85f:1.94f);
                RGB u=t.sample((x-ny*d*.5f)*.5f,(y+nx*d*.5f)*.5f);
                float curvature=clip(((nx*nx-ny*ny)*u.g-2*nx*ny*u.r)/max(1.f,u.b),-.6f,.6f)*.5f;
                RGB pt=a.sample(x-(ny+nx*curvature)*d,y+(nx-ny*curvature)*d);
                float w=(abs(j)==1?.94f:.54f)/(1+(pt-p).norm()/(160+.33f*f.b));
                sum=sum+pt*w;total+=w;
            }
            b(x,y)=mix(p,sum*(1/total),smooth((q-.07f)*1.35f)*signal*.96f);continue;
        }
        float rad=pass==0?4.7f:2.35f;
        RGB l=along(-rad),r=along(rad);
        float dl=(p-l).luma(),dr=(r-p).luma();
        float amp=abs(dl+dr);
        float sign=(dl-dr)*(dl+dr)/(sq(amp)+1);
        // Around a narrow peak, the far side may already be the opposite
        // flank. Reduce the footprint here and contract the line slightly.
        RGB farL=along(-rad*1.72f),farR=along(rad*1.72f);
        float turnL=smooth(((farL-l).luma()*dl/(abs(dl)+.01f)-1.5f)/(amp*.32f+3));
        float turnR=smooth(((r-farR).luma()*dr/(abs(dr)+.01f)-1.5f)/(amp*.32f+3));
        float bias=(turnL-turnR)*.24f;
        float move=(pass==0?3.5f:1.75f)*clip(sign+bias,-1,1);
        float mask=smooth((amp-5)/18)*smooth((min(abs(dl),abs(dr))+.5f)/3);
        RGB change{};
        if(dl*dr>=0){
            RGB z=along(move);
            change=(z-p)*(mask*(pass==0?.94f:.88f));
        }else if(pass==0){
            // Small luminance boost for the core of a thin dark/bright line.
            float size=min(abs(dl),abs(dr));
            float d=clip(.125f*size,0,7)*smooth((size-3)/13);
            change=gray(copysignf(d,dl));
        }
        float cap=pass==0?27.f:17.f;
        b(x,y)=bound(p+change*(strength/max(1.f,sqrtf(change.norm())/cap)));
    }
    return b;
}

// Recover local contrast in gently shaded strokes. Low-gradient areas keep their
// old tone. A single RGB offset avoids colored fringes on metal highlights.
Image accent(const Image& a,float amount){
    Image b(a.w,a.h);
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        RGB p=a(x,y);
        float center=p.luma(),sum=0,total=0;
        for(int j=-2;j<=2;j++)for(int i=-2;i<=2;i++){
            float v=a.edge(x+4*i,y+4*j).luma()-center;
            float w=1/(1+.65f*(i*i+j*j)+sq(v/56));
            sum+=v*w;total+=w;
        }
        float d=-sum/total;
        float change=clip(.30f*d,-6,6)*smooth((abs(d)-1.25f)/6);
        b(x,y)=bound(p+gray(change*amount));
    }
    return b;
}
Image detail(Image a,float amount){
    for(int pass=0;pass<4;pass++)a=edgePass(a,amount,pass);
    return accent(a,amount);
}

// Compare each neighborhood with its original low-frequency color. Smooth
// the correction rather than the stroke, so narrow edges stay in focus.
Image anchor(const Image& ref, Image fine,float fraction){
    Image delta(fine.w,fine.h);
    #pragma omp parallel for
    for(int y=0;y<fine.h;y++)for(int x=0;x<fine.w;x++){
        delta(x,y)=ref(x,y)-fine(x,y);
    }
    Image tmp(fine.w,fine.h);
    float kernel[]={.16f,.1473f,.1162f,.0778f,.0446f,.0217f,.009f,.0032f};
    for(int pass=0;pass<2;pass++){
        #pragma omp parallel for
        for(int y=0;y<fine.h;y++)for(int x=0;x<fine.w;x++){
            RGB c=delta(x,y)*kernel[0];
            for(int i=1;i<=7;i++){
                int u=pass?0:i,v=pass?i:0;
                c=c+(delta.edge(x-u,y-v)+delta.edge(x+u,y+v))*kernel[i];
            }
            tmp(x,y)=c;
        }
        swap(tmp,delta);
    }
    #pragma omp parallel for
    for(int y=0;y<fine.h;y++)for(int x=0;x<fine.w;x++){
        RGB d=delta(x,y);
        fine(x,y)=bound(fine(x,y)+d*(fraction/max(1.f,sqrtf(d.norm())/13)));
    }
    return fine;
}


using Map=Plane<float>;
struct Normal {float x,y,q;};
Normal normal(const Image& t,int x,int y){
    RGB f=t.sample(x*.5f,y*.5f);
    float len=sqrtf(sq(f.r)+sq(f.g))+.00001f;
    return {sqrtf(max(0.f,.5f+.5f*f.r/len)),copysignf(sqrtf(max(0.f,.5f-.5f*f.r/len)),f.g),clip(len/(f.b+18))};
}
// Closing with a convex octagon (two axis-aligned and two diagonal passes).
// Each pass reads the previous plane so min/max are symmetric under reversal.
void extremum(Map& a,Map& tmp,int r,int dx,int dy,bool hi){
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        float v=a(x,y);
        for(int i=-r;i<=r;i++){
            float z=a.edge(x+dx*i,y+dy*i);
            v=hi?max(v,z):min(v,z);
        }
        tmp(x,y)=v;
    }
    swap(a,tmp);
}
Map closeMap(Map a,int r){
    Map tmp(a.w,a.h);
    for(bool hi:{true,false}){
        extremum(a,tmp,r,1,0,hi);extremum(a,tmp,r,0,1,hi);
        extremum(a,tmp,(r+1)/2,1,1,hi);extremum(a,tmp,(r+1)/2,1,-1,hi);
    }
    return a;
}
Map difference(const Image& a){
    Map y(a.w,a.h);
    for(size_t i=0;i<y.v.size();i++)y.v[i]=a.v[i].luma();
    Map narrow=closeMap(y,3),wide=closeMap(y,7);
    for(size_t i=0;i<y.v.size();i++){
        float n=narrow.v[i]-y.v[i],w=wide.v[i]-y.v[i];
        y.v[i]=max(n,(w-3)*(.76f+.24f*smooth((w-19)/64)));
    }
    return y;
}
// Reconstruct a color field through each line from nearby uninked samples.
// Work on the two sides independently to avoid bleeding across a boundary.
Image paperUnder(const Image& a,const Map& d,const Image& tensor){
    Image out=a;
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        float e=d(x,y);
        if(e<1)continue;
        RGB c=a(x,y);auto t=normal(tensor,x,y);
        RGB sum{};float total=0;
        for(int j=0;j<8;j++){
            float cosA[]={1,.707107f,0,-.707107f,-1,-.707107f,0,.707107f};
            float u=t.x*cosA[j]-t.y*cosA[(j+6)%8],v=t.y*cosA[j]+t.x*cosA[(j+6)%8];
            float best=0;int at=0;
            for(int r=1;r<=29;r+=r<9?1:2){
                float gap=d.sample(x+r*u,y+r*v);
                float weight=1/(1+sq(gap/5.0f)+sq(float(r)/6));
                if(weight>best){best=weight;at=r;}
                if(gap<1.6f)break;
            }
            if(!at)continue;
            RGB col=a.sample(x+at*u,y+at*v);
            float w=best*best*(.18f+.82f*sq(cosA[j])+.26f*(1-t.q));
            w*=.08f+.92f*smooth(((col-c).luma()+.8f)/max(6.f,.72f*e));
            sum=sum+col*w;total+=w;
        }
        if(total<=0)continue;
        RGB p=sum*(1/total);
        float gain=(p-c).luma();
        if(gain<e*.84f)p=bound(p+gray(e*.84f-gain));
        out(x,y)=mix(c,p,smooth((e-1)/9));
    }
    // Suppress variations due to ray direction only where ink was removed.
    Image tmp=out;
    for(int j=0;j<3;j++){
        #pragma omp parallel for
        for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
            if(d(x,y)<1)continue;
            RGB c=out(x,y),sum=c;float total=1;
            int r=j==0?3:j==1?2:1;
            for(int k:{-r,0,r})for(int l:{-r,0,r}){
                RGB p=out.edge(x+k,y+l);
                float w=1/(1+(p-c).norm()/1050);
                sum=sum+p*w;total+=w;
            }
            tmp(x,y)=mix(c,sum*(1/total),smooth((d(x,y)-1)/7));
        }
        swap(out,tmp);
    }
    // Soften only the restored underpainting, including weak compression flecks.
    for(int j=0;j<2;j++){
        #pragma omp parallel for
        for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
            RGB c=out(x,y),s=c;float n=1;
            int r=2+j;
            for(int k:{-r,0,r})for(int l:{-r,0,r}){
                RGB p=out.edge(x+k,y+l);
                float w=1/(1+sq((p-c).norm()/218.f));s=s+p*w;n+=w;
            }
            tmp(x,y)=mix(c,s*(1/n),.78f);
        }
        swap(out,tmp);
    }
    return out;
}
struct Sep {Image ink;Map alpha;};
Sep separate(const Image& a,const Image& base,const Map& d,const Image& t){
    Image ink(a.w,a.h);Map alpha(a.w,a.h);
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        RGB p=base(x,y),c=a(x,y),diff=p-c;
        float contrast=diff.luma();
        if(contrast<1.6f)continue;
        auto n=normal(t,x,y);
        float peak=contrast;
        for(float r:{-5.f,-3.f,-1.5f,1.5f,3.f,5.f})peak=max(peak,d.sample(x+r*n.x,y+r*n.y));
        float density=clip(contrast/(peak*.81f+31.f))*smooth((peak-3)/18);
        float minimum=max({diff.r/(p.r+1),diff.g/(p.g+1),diff.b/(p.b+1)});
        float v=clip(max(density,minimum));
        if(v<.01f)continue;
        ink(x,y)=bound(p-diff*(1/v));alpha(x,y)=v;
    }
    return {move(ink),move(alpha)};
}

// Drop isolated, weak connected components. Preserve tiny high-contrast marks.
void prune(Map& a){
    vector<int> group;
    vector<unsigned char> seen(a.v.size());
    int count=0;
    for(int i=0;i<int(a.v.size());i++){
        if(seen[i]||a.v[i]<.08f)continue;
        group.clear();group.push_back(i);seen[i]=1;
        float peak=0;int xmin=a.w,xmax=0,ymin=a.h,ymax=0;
        for(size_t j=0;j<group.size();j++){
            int p=group[j],x=p%a.w,y=p/a.w;
            xmin=min(x,xmin);xmax=max(x,xmax);ymin=min(y,ymin);ymax=max(y,ymax);
            peak=max(peak,a.v[p]);
            for(int v=max(0,y-1);v<=min(y+1,a.h-1);v++)for(int u=max(0,x-1);u<=min(x+1,a.w-1);u++){
                int b=v*a.w+u;
                if(!seen[b]&&a.v[b]>=.08f){seen[b]=1;group.push_back(b);}
            }
        }
        int span=max(xmax-xmin,ymax-ymin);
        if(span<4||(span<10&&peak<.64f)||(span<15&&peak<.28f)){
            for(int p:group)a.v[p]=0;
            count++;
        }
    }
    printf("Rejected %d isolated components\n",count);
}
void tidy(Sep& sep,const Image& tensor){
    auto& a=sep.alpha;auto& ink=sep.ink;prune(a);
    int changed=0;
    for(int pass=0;pass<3;pass++){
        Map m(a.w,a.h);Image b(a.w,a.h);
        #pragma omp parallel for reduction(+:changed)
        for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
            auto n=normal(tensor,x,y);
            float v=a(x,y);RGB color=ink(x,y);
            m(x,y)=v;b(x,y)=color;
            if(n.q<.05f)continue;
            float bridge=0;RGB bc{};
            if(pass==0){
                for(float r:{3.f,5.f,7.f}){
                    float x1=x-r*n.y,y1=y+r*n.x,x2=x+r*n.y,y2=y-r*n.x;
                    float lo=min(a.sample(x1,y1),a.sample(x2,y2));
                    if(lo<=max(.36f,v+.18f))continue;
                    auto t=normal(tensor,int(x1),int(y1)),u=normal(tensor,int(x2),int(y2));
                    float align=min(abs(n.x*t.x+n.y*t.y),abs(n.x*u.x+n.y*u.y));
                    RGB c1=ink.sample(x1,y1),c2=ink.sample(x2,y2);
                    float w=lo*smooth((align-.82f)/.16f)*smooth(n.q*2)*smooth((86-sqrtf((c1-c2).norm()))/54);
                    if(w>bridge){bridge=w;bc=(c1+c2)*.5f;}
                }
            }
            float sum=v,total=1;RGB csum=color*v;
            for(float j:{-2.f,-1.f,1.f,2.f}){
                float r=j*(pass==0?2.5f:1.88f);
                float u=x-r*n.y,k=y+r*n.x;
                auto f=normal(tensor,int(u),int(k));
                float bend=(n.x*f.y-n.y*f.x)*(n.x*f.x+n.y*f.y)*.5f;
                u-=r*bend*n.x;k-=r*bend*n.y;
                int xx=int(floorf(u)),yy=int(floorf(k));
                for(int i=xx;i<=xx+1;i++)for(int h=yy;h<=yy+1;h++){
                    float w=(1-abs(i-u))*(1-abs(h-k))*(abs(j)>1?.41f:.78f);
                    float z=a.edge(i,h);total+=w;sum+=z*w;csum=csum+ink.edge(i,h)*(z*w);
                }
            }
            float coherence=smooth(n.q*1.5f);
            float newV=mix(v,sum/total,coherence*.84f);
            RGB newC=sum>0?mix(color,csum*(1/sum),v<.05f?1.f:coherence*.47f):color;
            if(bridge>newV){
                float old=newV;newV=mix(newV,bridge,.78f);newC=mix(newC,bc,1-old/newV);
                if(newV>v+.2f)changed++;
            }
            if(pass==2)newV=mix(newV,smooth(newV),.48f);
            m(x,y)=newV;b(x,y)=newC;
        }
        swap(a,m);swap(ink,b);
    }
    printf("Supported gap pixels %d\n",changed);
}

// Look for long one-sided contours in the reconstructed base color.
// Estimate the subpixel crossing of the color step and gate against existing ink.
void boundaries(Sep& lines,const Image& original,const Image& base){
    Image t=field(base);
    auto prior=lines.alpha;
    #pragma omp parallel for
    for(int y=0;y<base.h;y++)for(int x=0;x<base.w;x++){
        auto n=normal(t,x,y);
        if(n.q<.25f)continue;
        auto along=[&](float d){return base.sample(x+n.x*d,y+n.y*d).luma();};
        float l=along(-6),r=along(6),k=r-l,amp=abs(k);
        if(amp<22)continue;
        float span=abs(along(2)-along(-2));
        float slope=span/(amp+.01f);
        float f=(along(0)-l)/k;
        float dx=(f-(k>0?.42f:.58f))*4/max(.30f,slope);
        if(abs(dx)>2.8f)continue;
        float avoid=0;
        for(int j=-6;j<=6;j+=2)avoid=max(avoid,prior.sample(x+j*n.x,y+j*n.y)*(1-abs(j)*.073f));
        float opacity=smooth((n.q-.25f)/.51f)*smooth((amp-22)/53)*smooth((slope-.16f)/.38f)
            *smooth((2.45f-abs(dx))/1.48f)*(1-smooth(avoid/.7f))*.88f;
        if(opacity<.025f)continue;
        float prev=lines.alpha(x,y);
        float combined=prev+(1-prev)*opacity;
        RGB edge=bound(original(x,y)-gray(7.f));
        lines.ink(x,y)=mix(lines.ink(x,y),edge,opacity/combined);
        lines.alpha(x,y)=combined;
    }
}
// Fine white-paper proof. Reduce the visual weight of broad shadows by
// measuring the contrast at the stroke's center rather than its absolute tone.
Image proof(const Sep& lines,const Image& tensor){
    auto& a=lines.alpha;
    Image out(a.w,a.h);
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        float v=a(x,y);
        if(v<.035f){out(x,y)=gray(255);continue;}
        auto n=normal(tensor,x,y);
        float flank=0;
        for(float r:{3.f,5.f}){
            float left=a.sample(x-r*n.x,y-r*n.y),right=a.sample(x+r*n.x,y+r*n.y);
            flank+=(left+right)*.25f;
        }
        float score=v-.48f*flank;
        // Limit broad regions which do not have a local peak.
        float k=clip((v-flank+.08f)/.44f);
        float alpha=smooth((score-.06f)/.55f)*(.55f+.45f*smooth(n.q*1.6f))*(.66f+.34f*k);
        out(x,y)=gray(255-234*alpha);
    }
    return out;
}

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
Image reconstruct(const Image& src){
    auto paper=cleanPaper(src);
    auto fine=render(paper,4);
    fine=finishLines(fine);
    for(float s:{.39f,.2f})correct(fine,src,paper,4,s);
    const Image v1=move(fine);
    fine=anchor(v1,detail(v1,.76f),.79f);
    correct(fine,src,paper,4,.32f);
    return fine;
}
void sheet(const Image& src,const Image& ink,const Image& base,const Image& now,fs::path path){
    if(src.w!=886||src.h!=1920)return;
    Image z(4*344+24,5*224+32);fill(z.v.begin(),z.v.end(),gray(251));
    int top=0;
    for(auto [x,y]:vector<pair<int,int>>{{234,462},{639,407},{602,752},{329,844},{394,1155}}){
        for(int j=0;j<224;j++)for(int i=0;i<344;i++){
            int u=4*x+i*2,v=4*y+j*2,xx=i+352;
            z(i,top+j)=bound(bicubic(src,x+(i+.5f)*.5f-.5f,y+(j+.5f)*.5f-.5f));
            for(const Image* a:{&ink,&base,&now}){
                z(xx,top+j)=((*a)(u,v)+(*a)(u+1,v)+(*a)(u,v+1)+(*a)(u+1,v+1))*.25f;xx+=352;
            }
        }
        top+=232;
    }
    writeImage(z,path);
}
int run(int argc,wchar_t** argv){
    if(argc!=3){puts("LineStudy.exe input.jpg new_directory");return 1;}
    fs::path dir=argv[2];
    if(fs::exists(dir)&&!fs::is_empty(dir))throw runtime_error("Use an empty or new directory");
    Image src=readImage(argv[1]);
    if(int64_t(src.w)*src.h>10000000)throw runtime_error("Input above 10 megapixels");
    fs::create_directories(dir);
    auto a=reconstruct(src);
    auto t=field(a);
    auto d=difference(a);
    auto base=paperUnder(a,d,t);
    auto lines=separate(a,base,d,t);
    boundaries(lines,a,base);
    tidy(lines,t);
    Image view=proof(lines,t),out(a.w,a.h);
    for(size_t i=0;i<out.v.size();i++){
        float v=lines.alpha.v[i];RGB c=lines.ink.v[i];

        out.v[i]=mix(base.v[i],c,v);
    }
    correct(out,src,src,4,0);
    // Use the low-resolution residual to adjust ink color and base tone.
    // Leave the corrected transparency and stroke geometry unchanged.
    Image residual=reduce(out,4);
    for(size_t i=0;i<src.v.size();i++)residual.v[i]=src.v[i]-residual.v[i];
    #pragma omp parallel for
    for(int y=0;y<out.h;y++)for(int x=0;x<out.w;x++){
        float w=byteValue(lines.alpha(x,y)*255)/255.f;lines.alpha(x,y)=w;
        RGB delta=residual.sample((x+.5f)*.25f-.5f,(y+.5f)*.25f-.5f);
        delta=delta*(.44f/max(1.f,sqrtf(delta.norm())/16));
        auto q=[](RGB c){return RGB{float(byteValue(c.r)),float(byteValue(c.g)),float(byteValue(c.b))};};
        base(x,y)=q(base(x,y)+delta*((1-w)*.63f));
        lines.ink(x,y)=q(lines.ink(x,y)+delta*w);
        out(x,y)=q(mix(base(x,y),lines.ink(x,y),w));
    }
    correct(out,src,src,4,0);
    sheet(src,view,base,out,dir/"details.png");
    writeImage(reduce(view,4),dir/"preview.png");
    writeImage(reduce(base,4),dir/"wash.png");
    writeImage(reduce(out,4),dir/"thumb.png");
    saveInk(lines,dir/"ink.png");
    writeImage(view,dir/"lineart.png");
    writeImage(base,dir/"color.png");
    writeImage(out,dir/"merged.png");
    return 0;
}
int wmain(int argc,wchar_t** argv){
    Gdiplus::GdiplusStartupInput start;ULONG_PTR token;
    if(Gdiplus::GdiplusStartup(&token,&start,nullptr)!=Gdiplus::Ok)return 1;
    int code=1;
    try{code=run(argc,argv);}catch(const exception& e){fprintf(stderr,"Error: %s\n",e.what());}
    Gdiplus::GdiplusShutdown(token);return code;
}
