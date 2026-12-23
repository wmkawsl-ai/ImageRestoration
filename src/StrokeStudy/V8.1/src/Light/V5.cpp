// Daniya V5. In original JPG pixel coordinates, on a 4x canvas.
#include "../Polish/Core.h"
RGB round8(RGB c){return {float(byteValue(c.r)),float(byteValue(c.g)),float(byteValue(c.b))};}
float ease(float x,float a,float b){return smooth((x-a)/(b-a));}
float chroma(RGB c){return max(c.r,max(c.g,c.b))-min(c.r,min(c.g,c.b));}
void clips(const Image& img,fs::path p){
    Image tile(1440,1232);fill(tile.v.begin(),tile.v.end(),gray(231));
    auto paste=[&](int x,int y,int w,int h,int u,int v,float z){
        for(int j=0;j<h*z;j++)for(int i=0;i<w*z;i++)
            tile(i+u,j+v)=img.sample(x*4+(i+.5f)*4/z-.5f,y*4+(j+.5f)*4/z-.5f);
    };
    paste(240,470,180,100,0,0,4);paste(490,530,180,100,720,0,4);
    paste(205,206,480,160,0,404,3);
    paste(665,410,120,86,0,888,4);paste(350,836,120,86,480,888,4);paste(424,1174,120,86,960,888,4);
    writeImage(tile,p);
}

// A separate normal-blend layer below V3. Record every brush in premultiplied RGB.
struct Paint{
    const Image& base;
    const Sep& line;
    Sep layer;
    Paint(const Image& a,const Sep& b):base(a),line(b),layer{Image(a.w,a.h),Map(a.w,a.h)}{}
    void dab(int i,int j,RGB col,float a){
        a=clip(a)*(1-line.alpha(i,j));
        if(a<.00005f)return;
        layer.ink(i,j)=mix(layer.ink(i,j),bound(col),a);
        layer.alpha(i,j)=mix(layer.alpha(i,j),1.f,a);
    }
    // Local coordinates use the centers of original pixels on the reference canvas.
    template<class F>void rect(float x,float y,float w,float h,F f){
        for(int j=max(0,int(4*y));j<min(base.h,int(4*(y+h)+1));j++)
        for(int i=max(0,int(4*x));i<min(base.w,int(4*(x+w)+1));i++)
            f(i,j,(i+.5f)*.25f,(j+.5f)*.25f);
    }
    void oval(float x,float y,float w,float h,float tilt,RGB c,float a,float hardness=.35f){
        float ct=cosf(tilt),st=sinf(tilt),radius=h+w+1;
        rect(x-radius,y-radius,2*radius,2*radius,[&](int i,int j,float u,float v){
            float dx=u-x,dy=v-y;
            float r=sq((dx*ct+dy*st)/w)+sq((-dx*st+dy*ct)/h);
            if(r<1)dab(i,j,c,a*(1-ease(r,hardness*hardness,1)));
        });
    }
    // A tapered quadratic ribbon. Tangent follows the central arc, rounded to subpixel coverage.
    void brush(float x,float y,float cx,float cy,float ex,float ey,float w,RGB c,float a,float hard=.4f){
        float x0=min({x,cx,ex})-w-1,y0=min({y,cy,ey})-w-1;
        float dx=ex-x,dy=ey-y,L=sqrtf(dx*dx+dy*dy);
        if(L<.05f)return;
        dx/=L;dy/=L;
        float perp=(cy-y)*dx-(cx-x)*dy;
        rect(x0,y0,max({x,cx,ex})-x0+w+1,max({y,cy,ey})-y0+w+1,[&](int i,int j,float u,float v){
            float t=((u-x)*dx+(v-y)*dy)/L;
            if(t<=0||t>=1)return;
            float d=abs((v-y)*dx-(u-x)*dy-2*t*(1-t)*perp);
            float wid=w*sqrtf(4*t*(1-t))*(1.21f-.42f*t);
            float alpha=(1-ease(d,max(0.f,wid*hard-.11f),wid+.11f))*ease(t,0,.045f)*ease(t,1,.94f);
            dab(i,j,c,alpha*a);
        });
    }
    // Use the direction of the separated wash to refine transitions. Avoid boundaries
    // where the neighboring sample is on the other side of a drawn stroke.
    void model(){
        auto fieldMap=field(base);
        #pragma omp parallel for
        for(int y=0;y<base.h;y++)for(int x=0;x<base.w;x++){
            RGB p=base(x,y);float l=p.luma();
            if(l>252||line.alpha(x,y)>.92f)continue;
            Normal n=normal(fieldMap,x,y);
            if(n.q<.14f)continue;
            RGB sum{};float weight=0;
            for(float dist:{-22.f,-10.f,10.f,22.f}){
                float dx=n.x*dist,dy=n.y*dist;
                RGB q=base.sample(x+dx,y+dy);
                float barrier=max(line.alpha.sample(x+.3f*dx,y+.3f*dy),line.alpha.sample(x+.68f*dx,y+.68f*dy));
                float w=(1-barrier)/(1+sq((p-q).norm()/2600.f));
                sum=sum+q*w;weight+=w;
            }
            RGB d=p-sum*(1/max(weight,.0001f));
            float k=ease(weight,.67f,2.2f)*ease(n.q,.14f,.73f)*ease(sqrtf(d.norm()),1.8f,9);
            float lum=d.luma();float r=chroma(p);
            // Restrained cool values in folds, preserve achromatic paper and soft skin.
            float blue=ease(p.b-p.r,0,36),warm=ease(p.r-p.b,5,23);
            RGB bias=lum<0?RGB{-4,-3.5f,.2f}:RGB{2.6f,2.2f,2.7f};
            RGB delta=d*.31f+bias*ease(abs(lum),1,12);
            float gain=k*(.57f+.5f*blue+.2f*ease(r,35,105))*(1-.38f*warm);
            delta=delta*(1/max(1.f,sqrtf(delta.norm())/8.f));
            if(gain>.02f)dab(x,y,p+delta*4.f,.25f*gain);
        }
    }
    void eye(float x,float y,float tilt,float scale,float offset,float h){
        const RGB frost{247,254,255},violet{90,57,107};
        const float ct=cosf(tilt),st=sinf(tilt);
        rect(x-42,y-30,84,63,[&](int i,int j,float u,float v){
            float dx=u-x,dy=v-y;
            float s=(dx*ct+dy*st)/scale,t=(-dx*st+dy*ct)/scale;

            float rim=-18+.0060f*s*s;
            float lim=h+.036f*s-.0016f*s*s;
            float r=sqrtf(sq(s/34.f)+sq((t-2)/33.f));
            float gate=ease(r,.99f,.86f)*ease(t,rim-1,rim+3)*ease(t,lim+1,lim-3);
            if(offset<0)gate*=ease(s,-32.f,-28.8f)*ease(t,lim-1,lim-4);
            if(gate<=0)return;
            float d=sq((s-offset)/6.9f)+sq((t+.3f)/10.4f);
            float body=gate*ease(d,.6f,1.35f);
            dab(i,j,violet,.34f*ease(t,4,rim)*body);
            dab(i,j,{136,229,255},.365f*ease(t,-6,11)*body*(1-ease(s,-3,21)));
            dab(i,j,{255,173,221},.36f*ease(t,-4,10)*body*ease(s,-14,19));
            float phi=atan2f(t+2,s-offset);
            phi+=.05f*sinf(7.5f*phi+.08f*t)+.018f*cosf(phi*14.7f+t*.17f);
            float streak=sin(39*phi+.93f*sinf(8*phi))*sinf(21*phi+.3f)+.45f*sinf(75*phi+.3f);
            float whorl=body*ease(d,1,3)*ease(d,22,6)*ease(t,rim,0);
            dab(i,j,streak>0?frost:RGB{109,81,160},abs(streak)*.077f*whorl);
            float pupil=gate*ease(d,1,.43f);
            dab(i,j,{158,39,108},pupil*.49f*ease(t,4,-9));
            dab(i,j,{255,196,199},pupil*.67f*ease(t,-2,7));
        });
        auto point=[&](float u,float v,float w,float z,RGB c,float a,float hard){
            oval(x+scale*(u*ct-v*st),y+scale*(u*st+v*ct),w*scale,z*scale,tilt-.24f,c,a,hard);
        };
        point(-14,4,9.7f,5.2f,{179,251,255},.33f,0);
        point(-15.f,3.3f,3.2f,1.29f,frost,.75f,.56f);
        point(-11.9f,5.4f,.88f,.84f,frost,.94f,.6f);
        point(15.1f,6,4.1f,2.1f,{255,227,240},.61f,.40f);
        point(18.9f,3.2f,1,1.05f,frost,.88f,.7f);
        point(offset-3.3f,-7.1f,1.45f,1.25f,frost,.96f,.6f);
        point(offset+2.2f,4.8f,1.65f,.83f,{255,238,215},.85f,.54f);
        point(-23,-4,.83f,2.6f,{226,236,255},.38f,.4f);
    }

    void hair(){
        // center of the existing band, inclination of the strands, width, arc, intensity
        struct Band {float x,y,slope,rx,ry,f;};
        Band groups[]={{265,290,-.52f,27,42,.72f},{355,290,-.63f,26,44,.8f},
            {432,291,-.19f,14,40,.5f},{466,293,-.12f,22,49,1},{503,294,.05f,10,30,.49f},
            {537,300,.04f,19,40,.85f},{584,314,.12f,30,42,.8f},{614,324,.25f,12,33,.52f}};
        RGB pearl{255,254,250},ice{240,252,255},rose{205,112,153};
        int k=0;
        for(Band b:groups){
            float x=b.x,y=b.y,z=b.slope,w=b.rx,h=b.ry,f=b.f;
            // Slightly stronger local color just below each curved highlight.
            rect(x-w-35,y-2,2*w+70,h+50,[&](int i,int j,float u,float v){
                float t=v-y,s=u-x-z*t;
                RGB p=base(i,j);
                float m=ease(p.luma(),218,240)*ease(p.r-p.g,2,15)*ease(abs(s),w*1.45f,w*.4f);
                dab(i,j,rose,.115f*m*ease(t,2,22)*ease(t,h+45,h*.55f));
            });
            float idx=++k;
            for(int i=-4;i<=4;i++){
                float p=i*.21f;
                float noise=sinf(3.2f*idx+2.11f*i);
                float off=(p+.042f*noise)*w,cy=y+(3*p*p)+p*(idx<4?-5:4)+noise*3.4f;
                float height=(1-.54f*abs(p))*h*(.6f+.22f*sinf(i*1.74f+idx));
                float cx=x+off;
                float variation=.5f+.5f*cosf(1.59f*idx+i*1.81f);
                if(variation<.08f&&abs(i)>1)continue;
                float a=height*.45f,d=height*.55f;
                float width=w*(.082f+.14f*variation)*(.99f+.43f*noise);
                brush(cx-z*a,cy-a,cx-1,cy,cx+z*d,cy+d,width,pearl,(.3f+.42f*variation)*f,.16f);
                if(i%3==0&&i!=0)brush(cx-z*a*1.9f,cy-a*1.9f,cx+.3f,cy,cx+z*d*2.45f,cy+d*2.45f,.48f,ice,.3f*f);
                if(i==1||i==-2)oval(cx+width,cy-1,width*.62f,height*.12f,-atanf(z),pearl,.67f*f,.47f);
            }
        }
        // Long, individually tapered lights follow the bangs, ending within the host lock.
        brush(400,236,331,295,300,391,1.06f,pearl,.56f);
        brush(383,254,326,320,308,386,.48f,rose,.10f);
        brush(438,226,393,335,432,458,1.07f,pearl,.57f);
        brush(454,221,420,310,442,414,.57f,rose,.105f);
        brush(501,210,467,356,521,440,.91f,pearl,.85f);
        brush(546,227,537,389,583,445,.84f,pearl,.72f);
        brush(566,230,568,394,643,484,1.4f,pearl,.51f);
        brush(595,264,622,427,685,486,.7f,ice,.53f);
        brush(242,308,180,441,230,557,1.26f,pearl,.73f);
        brush(182,450,157,579,265,618,1.78f,ice,.51f);
        brush(515,425,575,539,676,561,.9f,pearl,.83f);
        brush(218,672,273,742,277,815,1.71f,ice,.38f);
        brush(172,670,148,751,221,798,.75f,pearl,.85f);
    }
    void jewel(float cx,float cy,float w,float h,float tilt,int type){
        const float ct=cosf(tilt),st=sinf(tilt);
        float extent=w+h;
        RGB sky{136,245,255},ice{245,255,255},violet{36,58,178};
        rect(cx-extent,cy-extent,extent*2,extent*2,[&](int i,int j,float u,float v){
            float x=((u-cx)*ct+(v-cy)*st)/w,y=((v-cy)*ct-(u-cx)*st)/h;
            RGB p=base(i,j);
            float gate=ease(x*x+y*y,1.02f,.7f)*ease(p.b-p.r,18,68);
            if(!gate)return;
            float a=atan2f(y,x),r=sqrtf(x*x+y*y);
            float facet=cosf(a*9.0f+r*2)*.68f+cosf(5*a-r*3)*.32f;
            dab(i,j,violet,gate*(.3f*ease(y,.18f,-.54f)+.22f*ease(r,.7f,1)));
            dab(i,j,sky,gate*.37f*ease(y,-.14f,.64f));
            dab(i,j,facet>0?ice:violet,gate*.19f*abs(facet)*ease(r,.2f,.6f));
            float ray=type==1?.69f*x+.65f*y+.07f*sinf(4*y):.53f*x+.74f*y+.12f;
            dab(i,j,ice,gate*(.17f*ease(abs(ray+.04f),.21f,.10f)+.085f*ease(abs(ray-.22f),.06f,0.f)));
        });
        auto P=[&](float x,float y,float a,float b,float t,float f){
            oval(cx+x*w*ct-y*h*st,cy+x*w*st+y*h*ct,a*w,b*h,t+tilt,ice,f,.64f);};
        P(-.42f,-.46f,type==3?.145f:.193f,.068f,-.67f,type==2?.52f:.8f);
        P(-.16f,-.60f,.042f,.045f,0,.93f);
        if(type!=2)P(.52f,.31f,.06f,.095f,.37f,.81f);
        P(.33f,.47f,.036f,.032f,.1f,.83f);
        P(-.50f,.34f,.061f,.04f,.04f,.62f);
        if(type==1)P(.48f,-.20f,.11f,.055f,-.66f,.82f);
    }
    void finish(){
        hair();
        eye(335.4f,530.2f,.058f,1.0f,3.6f,15);
        eye(558.7f,582.1f,.31f,.958f,-5.5f,12.2f);
        jewel(730,465,16.5f,21,.22f,1);
        jewel(413.2f,884.9f,24.8f,21.4f,-.11f,2);
        jewel(483.3f,1219.7f,24,21,.12f,3);
        RGB soft{255,251,244},pink{251,151,164};
        oval(319,568,60,25,.035f,pink,.083f,0);
        oval(574,620,47,24,.31f,pink,.073f,0);
        oval(446,586,19,14,.13f,{254,235,227},.36f,0);
        oval(444,589,3.15f,1.48f,-.18f,{255,252,247},.83f,.21f);
        oval(423,711,6.6f,1.62f,.08f,soft,.94f,.42f);
        oval(416,709,1.25f,.98f,.13f,soft,.94f,.36f);
        brush(400,883,412,868,428,869,.60f,soft,.65f);
        brush(462,1219,470,1200,491,1198,.58f,soft,.85f);
        brush(722,479,732,486,742,469,.81f,soft,.80f);
        // Short gleams on the metal, following its original value, not the adjacent white fabric.
        brush(339,851,353,860,375,863,.81f,soft,.59f);
        brush(396,926,402,916,414,915,.55f,soft,.79f);
        brush(409,946,413,948,424,948,.52f,soft,.75f);
        brush(414,884,417,890,416,896,.36f,soft,.86f);
        brush(450,1211,456,1192,474,1190,.61f,soft,.69f);
        oval(430,922,2.1f,1.28f,.53f,soft,.67f,.43f);
        oval(487,1256,1.75f,1.65f,.53f,soft,.83f,.33f);
        oval(704,443,1.71f,1.1f,-.6f,soft,.72f,.61f);
        // Soft reflected light at the inside of the two sleeves.
        for(float x:{79.f,746.f})rect(x-140,950,280,542,[&](int i,int j,float u,float v){
            RGB p=base(i,j);
            float gate=ease(p.b-p.r,3,13)*ease(p.luma(),176,224)*ease(p.luma(),249,236);
            float zone=ease(abs(u-x),137,50)*ease(abs(v-1216),260,129);
            dab(i,j,{177,218,248},.16f*zone*gate);
        });
    }
};

void sheet(const Image& a,const Image& b,fs::path p){
    vector<Rect> r={{219,460,204,110},{477,521,204,110},{357,244,204,110},{616,398,204,110},{314,829,204,110},{380,1162,204,110}};
    if(a.w!=3544||a.h!=7680)return;
    Image z(1232,2020);fill(z.v.begin(),z.v.end(),RGB{246,245,245});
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
    if(argc<2||argc>3){puts("V5.exe new_folder [proof]");return 1;}
    bool proof=argc==3;fs::path dir=argv[1];
    if(fs::exists(dir)&&!fs::is_empty(dir))throw runtime_error("Choose a new output folder");
    auto base=readImage("../Glaze/Final/color.png");auto lines=readInk("../Polish/Pressure/Daniya/ink.png");
    if(base.w!=3544||base.h!=7680||lines.ink.w!=base.w||lines.ink.h!=base.h)
        throw runtime_error("This study is specific to the 4x Daniya layers");
    fs::create_directories(dir);
    Paint artist(base,lines);
    artist.model();artist.finish();
    auto& s=artist.layer;Image out(base.w,base.h),color(base.w,base.h);long long blocked=0;
    for(int i=0;i<int(out.v.size());i++){
        float alpha=s.alpha.v[i];int v=byteValue(alpha*255);
        if(v<2)v=0;
        s.ink.v[i]=v?round8(s.ink.v[i]*(1/alpha)):RGB{};s.alpha.v[i]=v/255.f;
        float m=lines.alpha.v[i];RGB ink=lines.ink.v[i],bg=base.v[i];
        color.v[i]=round8(mix(bg,s.ink.v[i],s.alpha.v[i]));
        out.v[i]=round8(mix(color.v[i],ink,m));
        base.v[i]=round8(mix(bg,ink,m));
        if(m==1.f&&(base.v[i]-out.v[i]).norm()>0)blocked++;
    }
    auto ref=readImage("../../Daniya/original.jpg"),old=reduce(base,4),now=reduce(out,4);
    if(ref.w!=now.w||ref.h!=now.h)throw runtime_error("Reference image mismatch");
    auto error=[](RGB p){return (abs(p.r)+abs(p.g)+abs(p.b))/3.;};
    double a=0,b=0,c=0;
    for(int i=0;i<ref.w*ref.h;i++){
        a+=error(old.v[i]-ref.v[i]);b+=error(now.v[i]-ref.v[i]);c+=error(now.v[i]-old.v[i]);
    }
    printf("MAE V4 %.4f V5 %.4f change %.4f opaque ink changes %lld\n",a/ref.v.size(),b/ref.v.size(),c/ref.v.size(),blocked);
    writeImage(now,dir/"thumb.png");clips(out,dir/"focus.png");
    if(!proof){
        sheet(base,out,dir/"details.png");
        saveInk(s,dir/"light.png");
        writeImage(color,dir/"color.png");writeImage(out,dir/"merged.png");
    }
    return 0;
}
int wmain(int argc,wchar_t** argv){
    Gdiplus::GdiplusStartupInput start;ULONG_PTR token;
    if(Gdiplus::GdiplusStartup(&token,&start,nullptr)!=Gdiplus::Ok)return 1;
    int code=1;try{code=run(argc,argv);}catch(const exception& e){fprintf(stderr,"Error: %s\n",e.what());}
    Gdiplus::GdiplusShutdown(token);return code;
}
