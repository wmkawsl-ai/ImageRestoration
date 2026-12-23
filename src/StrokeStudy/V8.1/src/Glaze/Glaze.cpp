// V4. Repaint the wash below the unchanged Pressure ink layer.
#include "../Polish/Core.h"
RGB rounded(RGB c){return {float(byteValue(c.r)),float(byteValue(c.g)),float(byteValue(c.b))};}
float ease(float x,float a,float b){return smooth((x-a)/(b-a));}
float chroma(RGB c){return max({c.r,c.g,c.b})-min({c.r,c.g,c.b});}
// A coarse paper wash for hue and illumination. Keep strong edges out of the average.
Image wash(const Image& im,int step){
    Image out(im.w,im.h);
    #pragma omp parallel for
    for(int y=0;y<im.h;y++)for(int x=0;x<im.w;x++){
        RGB p=im(x,y),acc{}; float w=0;
        for(int j=-3;j<=3;j++)for(int i=-3;i<=3;i++){
            RGB q=im.edge(x+i*step,y+j*step);
            float a=1.f/(1.f+.28f*(i*i+j*j)+sq((q-p).norm()/1620.f));
            acc=acc+q*a;w+=a;
        }
        out(x,y)=acc*(1/w);
    }
    return out;
}
// Directional diffusion in the wash. The midpoint test rejects samples on the far side of a stroke.
Image soften(const Image& a,const Map& ink,const Image& tensor,float radius){
    Image b(a.w,a.h);
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        RGB p=a(x,y),sum=p;float total=1;
        Normal n=normal(tensor,x,y);
        float cutoff=98+65*ease(chroma(p),8,70);
        for(int i=0;i<8;i++){
            float u=(i==0?1.f:i==1?-1.f:i<4?0:i%2?.7071f:-.7071f);
            float v=(i<2?0:i==2?1.f:i==3?-1.f:i<6?.7071f:-.7071f);
            u*=radius;v*=radius*(1-.54f*n.q);
            float dx=-u*n.y+v*n.x,dy=u*n.x+v*n.y;
            RGB q=a.sample(x+dx,y+dy);
            float fence=ink.sample(x+.5f*dx,y+.5f*dy);
            float weight=(1-.94f*fence)/(1+sq((q-p).norm()/cutoff));
            sum=sum+q*weight;total+=weight;
        }
        b(x,y)=mix(p,sum*(1/total),.88f);
    }
    return b;
}
// Replace shallow steps in very light, low-chroma regions by a local color wash.
// Do not draw from neighbors across an ink stroke or from white specular peaks.
Image evenWash(const Image& a,const Map& line){
    Image out(a.w,a.h);
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        RGB p=a(x,y);float v=p.luma();out(x,y)=p;
        float gate=ease(v,197,226)*(1-ease(v,242,253))*(1-ease(chroma(p),31,55))*(1-line(x,y));
        if(gate<.01f)continue;
        RGB sum=p;float w=1.f;
        for(int j=-3;j<=3;j++)for(int i=-3;i<=3;i++){
            if(!i&&!j)continue;
            auto q=a.edge(x+i*7,y+j*7);
            float cross=max(line.edge(x+i*2,y+j*2),line.edge(x+i*5,y+j*5));
            float weight=(1-cross)/(1+.15f*(i*i+j*j)+sq((p-q).norm()/218.f));
            sum=sum+q*weight;w+=weight;
        }
        RGB drift=sum*(1/w)-p;
        out(x,y)=mix(p,p+drift,.77f*gate*(1-ease(sqrtf(drift.norm()),4,10)));
    }
    return out;
}
// Increase separation of large adjacent colors without drawing an extra dark edge.
Image pigment(const Image& a,const Map& ink,const Image& tensor,const Image& local,const Image& broad,float power){
    Image out(a.w,a.h);
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        RGB p=a(x,y);
        float u=(x+.5f)*.25f-.5f,v=(y+.5f)*.25f-.5f;
        RGB m=local.sample(u,v),b=broad.sample(u,v);
        Normal n=normal(tensor,x,y);
        RGB edge{};
        if(n.q>.10f){
            float dx=n.x*6.2f,dy=n.y*6.2f;
            RGB left=a.sample(x-dx,y-dy),right=a.sample(x+dx,y+dy);
            RGB d=right-left;
            float dd=d.norm(),contrast=sqrtf(dd);
            float k=clip(((p-left).norm()-(p-right).norm())/(2*dd+.001f)+.5f);
            float fit=sqrtf((p-mix(left,right,k)).norm());
            float clean=(1-ease(fit,3,13))*ease(contrast,7,30)*(1-ease(contrast,110,180));
            float block=max(ink.sample(x-dx*.58f,y-dy*.58f),ink.sample(x+dx*.58f,y+dy*.58f));
            edge=d*((smooth(k)-k)*.89f*clean*n.q*(1-block));
        }
        float lum=p.luma(),sat=chroma(p);
        float surface=ease(255-lum,2,18);
        float rich=ease(sat,15,68);
        float pale=ease(lum,196,233)*(1-ease(sat,30,56));
        float dip=clip((b.luma()-lum)/32.f);
        float rise=clip((lum-m.luma())/23.f);
        float shine=clip((lum-b.luma())/27.f);
        float white=ease(lum,221,249);
        float shadow=(.64f*dip+.36f*clip((m.luma()-lum)/17.f))*surface;
        // Deepen the cool side of existing shadows, glaze warm colors with their own hue.
        RGB glaze=(p-gray(lum))*((.125f+.055f*rich)*surface*(1-.63f*pale));
        glaze=glaze+RGB{-4.6f,-6.5f,-2.1f}*(shadow*(1-.45f*pale));
        RGB light=RGB{6.8f,7.2f,8.2f}*(.63f*rise+.37f*shine)*(.66f+.55f*rich+.24f*white);
        RGB reflected=RGB{-1.6f,1.2f,3.8f}*(rich*shine);
        RGB body=(p-m)*.24f+(m-b)*.13f;
        body=body*(1/max(1.f,sqrtf(body.norm())/5.5f));
        RGB delta=glaze+edge+light+reflected+body*(1-.46f*pale);
        // Shape the edges of existing pale highlights without adding new points.
        float peak=ease(lum,237,252)*ease(lum-b.luma(),4,16)*pale;
        delta=delta+RGB{2,4,6}*peak;
        delta=delta*(power*(1-.8f*ink(x,y))/max(1.f,sqrtf(delta.norm())/16.f));
        out(x,y)=rounded(p+delta);
    }
    return out;
}
void sheet(const Image& a,const Image& b,fs::path p){
    vector<Rect> r={{219,460,204,110},{357,244,204,110},{616,398,204,110},{314,829,204,110},{380,1162,204,110}};
    if(a.w!=3544||a.h!=7680)return;
    Image z(1232,1682);fill(z.v.begin(),z.v.end(),RGB{246,245,245});
    int top=0;
    for(auto k:r){
        for(int j=0;j<330;j++)for(int i=0;i<612;i++){
            float x=4*k.x+(i+.5f)*4/3-.5f,y=4*k.y+(j+.5f)*4/3-.5f;
            z(i,top+j)=a.sample(x,y);z(i+620,top+j)=b.sample(x,y);
        }
        top+=338;
    }
    writeImage(z,p);
}
int run(int argc,wchar_t** argv){
    if(argc<5||argc>6){puts("Glaze.exe color.png ink.png reference.jpg new_output [amount]");return 1;}
    fs::path dir=argv[4];
    if(fs::exists(dir)&&!fs::is_empty(dir))throw runtime_error("Use a new output folder");
    float power=argc==6?stof(argv[5]):1.f;
    if(!(power>=0&&power<=1.6f))throw runtime_error("Invalid amount");
    auto ref=readImage(argv[3]);auto base=readImage(argv[1]);auto lines=readInk(argv[2]);
    int w=base.w,h=base.h;
    if(lines.ink.w!=w||lines.ink.h!=h||4*ref.w!=w||4*ref.h!=h)throw runtime_error("Expected 4x separated layers");
    fs::create_directories(dir);
    auto reduced=reduce(base,4);
    auto local=wash(reduced,2),broad=wash(local,6),tensor=field(base);
    auto paint=soften(base,lines.alpha,tensor,2.6f);
    paint=soften(paint,lines.alpha,tensor,5.3f);
    paint=soften(paint,lines.alpha,tensor,8.2f);
    paint=evenWash(paint,lines.alpha);
    paint=pigment(paint,lines.alpha,tensor,local,broad,power);
    Image result(w,h);long long changed=0;
    for(int i=0;i<w*h;i++){
        RGB a=base.v[i];float alpha=lines.alpha.v[i];RGB ink=lines.ink.v[i];
        paint.v[i]=rounded(mix(a,paint.v[i],ease(power,0,.7f)*(1-alpha*alpha)));
        result.v[i]=rounded(mix(paint.v[i],ink,alpha));
        base.v[i]=rounded(mix(a,ink,alpha));
        if((base.v[i]-result.v[i]).norm()>0)changed++;
    }
    auto thumb=reduce(result,4),old=reduce(base,4);
    auto error=[](RGB p){return (abs(p.r)+abs(p.g)+abs(p.b))/3.;};
    double d=0,m=0,n=0;
    for(int i=0;i<ref.w*ref.h;i++){
        m+=error(old.v[i]-ref.v[i]);n+=error(thumb.v[i]-ref.v[i]);d+=error(thumb.v[i]-old.v[i]);
    }
    printf("MAE V3 %.4f V4 %.4f delta %.4f pixels changed %lld\n",m/ref.v.size(),n/ref.v.size(),d/ref.v.size(),changed);
    writeImage(thumb,dir/"thumb.png");sheet(base,result,dir/"details.png");
    writeImage(paint,dir/"color.png");writeImage(result,dir/"merged.png");return 0;
}
int wmain(int argc,wchar_t** argv){
    Gdiplus::GdiplusStartupInput start;ULONG_PTR token;
    if(Gdiplus::GdiplusStartup(&token,&start,nullptr)!=Gdiplus::Ok)return 1;
    int code=1;try{code=run(argc,argv);}catch(const exception& e){fprintf(stderr,"Error: %s\n",e.what());}
    Gdiplus::GdiplusShutdown(token);return code;
}
