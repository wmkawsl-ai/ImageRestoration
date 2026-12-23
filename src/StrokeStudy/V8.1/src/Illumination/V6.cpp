// Daniya V6. In original JPG pixel coordinates, on a 4x canvas.
#include "../Polish/Core.h"
RGB round8(RGB c){return {float(byteValue(c.r)),float(byteValue(c.g)),float(byteValue(c.b))};}
float ease(float x,float a,float b){return smooth((x-a)/(b-a));}


void inspect(const Image& a,fs::path file){
    Image z(1250,1684);fill(z.v.begin(),z.v.end(),RGB{248,246,249});
    auto crop=[&](int x,int y,int w,int h,int u,int v,int k){
        for(int j=0;j<h*k;j++)for(int i=0;i<w*k;i++)
            z(i+u,j+v)=a.sample(x*4+(i+.5f)*4/k-.5f,y*4+(j+.5f)*4/k-.5f);
    };
    crop(168,300,625,304,0,0,2);
    crop(10,700,212,220,0,616,2);crop(312,754,206,220,430,616,2);crop(586,689,201,220,848,616,2);
    crop(248,1085,438,306,0,1072,2);crop(669,355,185,285,880,1072,2);
    writeImage(z,file);
}

// A separate normal-blend layer between the V5 base and V3 ink. Record every brush in premultiplied RGB.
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
    // The local brush positions use the 2x reference sheet. Variable radii follow a
    // Catmull-Rom spine, with max coverage so a bend cannot darken its own center.
    struct Point {float x,y,w;};
    float ox=0,oy=0;
    void frame(float x,float y){ox=x;oy=y;}
    void pool(float x,float y,float w,float h,float tilt,RGB c,float strength,float hardness=0){
        oval(ox+x*.5f,oy+y*.5f,w*.5f,h*.5f,tilt,c,strength,hardness);
    }
    void path(RGB col,float amount,float hardness,initializer_list<Point> knots){
        vector<Point> p(knots);
        float left=1e4f,top=left,right=0,bottom=0;
        for(auto& q:p){q.x=(q.x+2*ox)*2-.5f;q.y=(q.y+2*oy)*2-.5f;q.w*=2;
            left=min(left,q.x-q.w);right=max(right,q.x+q.w);
            top=min(top,q.y-q.w);bottom=max(bottom,q.y+q.w);}
        int l=max(0,int(left)-16),t=max(0,int(top)-16),r=min(base.w,int(right)+17),b=min(base.h,int(bottom)+17);
        if(l>=r||t>=b)return;
        Map mark(r-l,b-t);
        for(int k=1;k<(int)p.size();k++){
            auto A=p[max(0,k-2)],B=p[k-1],C=p[k],D=p[min(k+1,int(p.size())-1)];
            float len=sqrtf(sq(B.x-C.x)+sq(B.y-C.y));
            int n=max(3,int(len/.68f));
            for(int s=0;s<=n;s++){
                float u=float(s)/n;
                auto curve=[u](float a,float b,float c,float d){
                    return b+((c-a)+(a*2-b*5+c*4-d+(b*3-a-c*3+d)*u)*u)*(.5f*u);
                };
                float x=curve(A.x,B.x,C.x,D.x),y=curve(A.y,B.y,C.y,D.y),w=curve(A.w,B.w,C.w,D.w);
                if(w<=.02f)continue;
                float cut=max(0.f,w*hardness-.46f),out=w+.42f;
                for(int j=max(t,int(y-out));j<min(b,int(y+out)+1);j++){
                    float yy=sq(y-j);
                    for(int i=max(l,int(x-out));i<min(r,int(x+out)+1);i++){
                        float dd=yy+sq(x-i);if(dd>=out*out)continue;
                        float &m=mark(i-l,j-t);
                        m=max(m,(1-ease(sqrtf(dd),cut,out))*min(w,1.f));
                    }
                }
            }
        }
        for(int j=t;j<b;j++)for(int i=l;i<r;i++)if(mark(i-l,j-t)>0)
            dab(i,j,col,mark(i-l,j-t)*amount);
    }
    void cast(){
        RGB rose{164,81,115},soft{177,97,126},plum{107,69,108},violet{95,93,151};
        frame(168,300);
        // Forehead, outer locks and soft fringe half-shadow.
        path(soft,.19f,.18f,{{433,25,0},{387,103,16},{329,193,25},{280,285,20},{254,341,2}});
        path(rose,.18f,.38f,{{425,45,0},{383,108,5},{327,185,8},{293,246,4},{270,281,0}});
        path(soft,.13f,.1f,{{297,251,1},{294,317,10},{301,361,6},{316,396,0}});
        path(plum,.105f,.06f,{{429,83,0},{424,196,18},{449,316,23},{508,404,27},{574,459,11},{611,477,0}});
        path(rose,.17f,.4f,{{447,259,0},{470,336,7},{512,397,10},{550,429,9},{576,439,0}});
        path(soft,.15f,.24f,{{518,393,0},{569,450,14},{620,492,18},{671,518,12},{697,526,0}});
        path(rose,.135f,.35f,{{547,421,0},{585,465,7},{625,494,6},{668,510,0}});
        path(soft,.12f,.12f,{{630,306,0},{659,398,10},{701,460,16},{750,485,4},{770,503,0}});
        path(plum,.11f,.05f,{{176,436,0},{198,502,17},{222,556,23},{252,594,11},{305,611,0}});
        // Cast shade over the upper part of each eye, above the irises.
        path(plum,.25f,.08f,{{190,456,0},{250,420,10},{304,409,14},{365,411,15},{403,430,8},{437,466,0}});
        path(plum,.24f,.08f,{{707,549,0},{750,535,12},{791,533,15},{833,544,16},{880,571,13},{909,601,0}});
        path(rose,.15f,.23f,{{800,492,0},{865,520,19},{936,555,24},{998,568,16},{1057,564,0}});
        // Overlapping hair sections; keep luminous gaps between the locks.
        path(rose,.18f,.28f,{{657,113,0},{679,242,7},{709,349,15},{751,419,20},{803,470,0}});
        path(rose,.14f,.18f,{{775,216,0},{796,321,9},{838,413,18},{901,487,18},{949,529,0}});
        path(plum,.12f,.16f,{{903,448,0},{960,495,9},{1030,530,14},{1086,531,0}});
        path(rose,.12f,.25f,{{200,133,0},{210,208,11},{188,308,9},{181,397,0}});
        path(rose,.13f,.18f,{{99,278,0},{111,402,11},{159,532,7},{187,567,0}});
        // Each hand has a narrow occlusion core and a wider, warm penumbra.
        frame(10,700);
        path(soft,.19f,.12f,{{62,230,0},{125,301,16},{176,316,24},{240,309,22},{288,287,9},{296,268,0}});
        path(rose,.22f,.32f,{{98,264,0},{145,307,6},{172,301,4},{193,309,5},{216,307,4},{230,301,4},{251,304,5},{280,289,0}});
        path(rose,.23f,.13f,{{279,279,0},{301,303,8},{351,315,16},{397,304,0}});
        path(soft,.21f,.25f,{{112,127,0},{147,195,7},{164,235,10},{174,288,0}});
        path(soft,.21f,.23f,{{183,91,0},{211,160,6},{240,228,8},{227,292,0}});
        path(soft,.22f,.18f,{{267,70,0},{283,116,7},{307,174,10},{299,227,0}});
        frame(586,689);
        path(soft,.26f,.08f,{{121,244,0},{147,283,16},{192,300,20},{224,317,24},{278,316,15},{322,281,0}});
        path(rose,.28f,.28f,{{123,231,0},{146,279,5},{190,289,5},{222,310,6},{259,304,4},{283,310,4},{324,280,0}});
        path(rose,.20f,.15f,{{12,254,0},{52,279,5},{86,286,9},{113,280,7},{132,252,0}});
        path(soft,.21f,.22f,{{198,60,0},{168,107,7},{135,155,9},{144,227,0}});
        path(soft,.21f,.22f,{{282,89,0},{236,142,7},{205,189,9},{203,263,0}});
        path(soft,.17f,.26f,{{355,138,0},{308,186,7},{279,227,9},{265,291,0}});
        frame(312,754);
        path(rose,.21f,.13f,{{103,-9,0},{148,37,19},{195,66,27},{247,54,25},{323,14,1}});
        path(plum,.18f,.16f,{{113,-4,0},{166,47,8},{198,58,9},{235,50,8},{314,20,0}});
        path(rose,.185f,.07f,{{11,242,0},{74,280,11},{151,311,17},{210,319,10},{268,298,14},{313,269,10},{342,227,0}});
        path(soft,.22f,.24f,{{230,305,0},{252,335,7},{267,362,10},{260,387,9},{231,396,7},{247,439,3}});
        // Soft violet contact shadows below collar, bow and hanging ribbon.
        frame(248,1085);
        path(violet,.15f,.15f,{{45,64,0},{160,120,10},{268,146,14},{353,176,13},{400,205,1}});
        path(violet,.19f,.14f,{{123,212,0},{140,336,13},{189,444,19},{213,479,25},{280,448,24},{359,400,0}});
        path(violet,.19f,.18f,{{521,317,0},{581,354,19},{688,397,18},{781,422,16},{806,389,0}});
        path(plum,.14f,.12f,{{372,214,0},{375,273,12},{395,313,17},{432,337,13},{468,348,0}});
        path(plum,.18f,.15f,{{544,235,0},{559,275,10},{539,327,14},{506,348,5},{491,351,0}});
        path(violet,.15f,.25f,{{504,360,0},{524,397,12},{535,443,13},{514,485,10},{518,562,0}});
        frame(669,355);
        path(plum,.18f,.12f,{{84,300,0},{116,312,9},{163,298,13},{189,261,14},{200,223,0}});
        path(plum,.17f,.14f,{{224,221,1},{257,288,15},{286,327,19},{270,402,10},{294,453,0}});
    }

    void bounce(){
        // Diffuse reflected light is brightest on the faces of the neighboring
        // surfaces facing each gem; avoid washing out dark edges or near-white areas.
        auto reflect=[&](float x,float y,float w,float h,RGB hue,float amount){
            rect(x-w,y-h,2*w,2*h,[&](int i,int j,float u,float v){
                float q=sq((u-x)/w)+sq((v-y)/h);
                if(q>1)return;
                RGB p=base(i,j);
                float l=p.luma();
                float mid=ease(l,15,67)*ease(l,252,162);
                float fade=ease(q,.0f,.10f)*sq(1-q);
                float blue=ease(p.b-p.r,42,110);
                dab(i,j,hue,amount*mid*fade*(1-.82f*blue));
            });
        };
        reflect(731,464,58,69,{117,219,253},.25f);
        reflect(414,884,84,58,{102,201,249},.33f);
        reflect(484,1221,89,79,{91,202,255},.38f);
        RGB ice{142,223,255},lilac{154,163,227},warm{255,213,164},rose{255,177,184};
        frame(312,754);
        path(ice,.26f,.05f,{{66,265,0},{116,273,7},{141,277,9},{160,296,0}});
        path(ice,.39f,.15f,{{254,305,0},{269,278,7},{265,240,5},{252,226,0}});
        path(ice,.36f,.15f,{{157,289,0},{146,265,5},{151,241,0}});
        path(ice,.28f,.10f,{{188,321,0},{218,317,6},{242,325,0}});
        pool(206,339,42,23,.15f,ice,.13f);
        pool(247,366,29,34,-.32f,warm,.19f);
        path(lilac,.14f,.05f,{{46,110,1},{66,144,18},{124,185,33},{176,196,12},{213,194,0}});
        frame(248,1085);
        path(ice,.35f,.09f,{{398,219,0},{382,255,6},{395,296,9},{429,323,0}});
        path(ice,.43f,.13f,{{500,331,1},{531,308,8},{546,268,6},{541,234,0}});
        path(ice,.34f,.19f,{{444,326,0},{468,340,9},{490,341,3},{501,331,0}});
        pool(469,388,33,67,.12f,ice,.18f);
        pool(346,300,75,66,.12f,ice,.12f);
        pool(584,295,70,73,.13f,ice,.12f);
        frame(669,355);
        path(ice,.24f,.03f,{{60,256,0},{75,294,6},{126,304,10},{158,284,0}});
        path(ice,.29f,.22f,{{166,186,0},{173,208,5},{163,242,6},{147,273,0}});
        pool(176,327,47,91,-.2f,ice,.102f);
        pool(228,254,24,89,-.14f,ice,.14f);
        frame(168,300);
        // Pale warm bounce from the face into the underside of the bangs.
        pool(377,223,60,135,.19f,warm,.11f);
        pool(126,478,49,124,-.28f,ice,.128f);
        path(rose,.13f,.1f,{{615,82,0},{600,230,26},{635,367,29},{669,453,8},{682,477,0}});
        path(rose,.15f,.06f,{{867,412,0},{932,472,33},{1030,522,13},{1094,526,0}});
        // Reflections from the collar and cuffs.
        frame(0,0);
        oval(466,805,34,49,.5f,ice,.103f,0.f);
        oval(331,791,17,57,.02f,ice,.10f,0.f);
        oval(257,829,29,58,-.15f,ice,.115f,0.f);
        oval(104,944,51,18,-.29f,ice,.13f,0.f);
        oval(736,947,69,19,-.095f,ice,.16f,0.f);
        oval(597,978,47,107,.19f,{199,222,255},.137f,0.f);
        oval(191,1018,51,104,-.33f,{255,203,191},.13f,0.f);
        oval(687,1511,117,24,-.10f,ice,.076f,0.f);
        oval(331,1595,132,33,-.09f,lilac,.052f,0.f);
    }
    void surfaces(){
        RGB ivory{255,253,240},ice{218,249,255},pearl{255,255,255},pink{255,220,223};
        // Select only the existing cool folds, gilding and reflected edges. A shared
        // upper-left key gives satin a wide response and metal a narrow response.
        rect(0,921,886,674,[&](int i,int j,float x,float y){
            RGB p=base(i,j);float l=p.luma();
            if(l<62||l>250)return;
            float main=ease(y,921,1015)*ease(y,1595,1500);
            float steel=ease(p.b-p.r,2,18)*ease(p.b-p.r,67,37);
            float gold=ease(p.r-p.b,10,35)*ease(p.g-p.b,6,23)*ease(l,239,193)*ease(l,73,128);
            float bow=ease(abs(x-476),201,148)*ease(abs(y-1330),230,151);
            float fabric=steel*ease(l,125,191)*ease(l,251,223);
            if(gold*bow+fabric<.006f)return;
            float d=base.edge(i-9,j-13).luma()-base.edge(i+9,j+13).luma();
            float gleam=ease(d,3,29),shade=ease(-d,3,26);
            float sparkle=ease(sinf(x*.072f-y*.027f)+cosf(y*.107f+x*.068f),-.52f,1.75f);
            dab(i,j,{141,151,201},main*shade*fabric*.12f);
            dab(i,j,{246,253,255},main*fabric*(.035f+gleam*.20f));
            dab(i,j,{249,185,99},main*gold*bow*(.08f+.17f*shade));
            dab(i,j,ivory,main*gold*bow*gleam*(.13f+.58f*sparkle));
        });
        frame(248,1085);
        // Preserve the ribbon pattern; highlights follow folds and existing trim.
        path(pearl,.85f,.55f,{{141,198,0},{192,186,1.8f},{233,194,1.2f},{263,205,0}});
        path(ice,.70f,.14f,{{144,240,0},{149,308,5},{175,374,10},{194,410,0}});
        path(pearl,.76f,.24f,{{246,208,0},{284,235,7},{315,240,3},{338,251,0}});
        path(pearl,.77f,.23f,{{278,294,0},{328,303,6},{369,317,1}});
        path(pearl,.86f,.31f,{{558,248,0},{600,222,6},{643,178,8},{672,156,0}});
        path(pearl,.72f,.16f,{{559,275,0},{591,288,5},{638,318,12},{675,343,0}});
        path(ice,.73f,.20f,{{584,369,0},{655,388,7},{757,396,0}});
        path(ivory,.85f,.55f,{{398,232,0},{407,215,2.2f},{426,205,1.5f},{437,209,0}});
        path(ice,.89f,.36f,{{506,323,0},{531,309,2},{540,290,0}});
        path(pearl,.82f,.62f,{{451,383,0},{467,367,2.7f},{486,371,0}});
        path(ice,.80f,.46f,{{458,452,0},{481,463,3.1f},{508,450,0}});
        frame(312,754);
        path(ice,.73f,.3f,{{49,171,0},{64,180,2.3f},{99,187,1.7f},{116,188,0}});
        path(pearl,.59f,.41f,{{99,202,0},{111,239,2.4f},{128,263,0}});
        path(ivory,.89f,.48f,{{171,234,0},{192,218,2.1f},{214,215,0}});
        path(ivory,.86f,.52f,{{174,345,0},{181,334,1.8f},{199,328,0}});
        path(ice,.75f,.34f,{{268,241,0},{302,221,2.1f},{335,183,0}});
        frame(168,300);
        path(ivory,.77f,.24f,{{23,287,0},{62,154,2.6f},{115,54,0}});
        path(ivory,.70f,.23f,{{273,123,0},{219,223,2.7f},{191,328,0}});
        path(ice,.53f,.28f,{{498,82,0},{525,249,1.55f},{572,366,0}});
        path(pearl,.49f,.28f,{{774,146,0},{821,297,1.5f},{891,426,0}});
        path(pearl,.78f,.27f,{{1027,153,0},{1052,270,1.85f},{1060,356,0}});
        path(ice,.85f,.41f,{{282,476,0},{298,485,1.7f},{319,485,0}});
        path(ice,.82f,.42f,{{757,581,0},{777,589,1.45f},{800,595,0}});
        frame(10,700);
        pool(202,156,19,54,-.5f,ivory,.25f);
        pool(108,173,17,49,-.58f,ivory,.23f);
        pool(344,271,22,6,.08f,pink,.43f);
        path(pearl,.72f,.24f,{{307,256,0},{327,253,1.8f},{339,256,0}});
        frame(586,689);
        pool(220,111,19,64,.76f,ivory,.28f);
        pool(293,146,20,59,.73f,ivory,.29f);
        path(pearl,.76f,.35f,{{60,211,0},{80,215,1.6f},{91,222,0}});
    }
};

void sheet(const Image& a,const Image& b,fs::path p){
    vector<Rect> r={{229,461,204,110},{479,510,204,110},{580,759,204,110},{310,811,204,110},{624,407,204,110},{374,1160,204,110}};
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
    if(argc<2||argc>3){puts("V6.exe new_folder [proof]");return 1;}
    bool proof=argc==3;fs::path dir=argv[1];
    if(fs::exists(dir)&&!fs::is_empty(dir))throw runtime_error("Choose a new output folder");
    auto base=readImage("../Light/Daniya/color.png");auto lines=readInk("../Polish/Pressure/Daniya/ink.png");
    if(base.w!=3544||base.h!=7680||lines.ink.w!=base.w||lines.ink.h!=base.h)
        throw runtime_error("This study is specific to the 4x Daniya layers");
    fs::create_directories(dir);
    auto before=readImage("../Light/Daniya/merged.png");
    if(before.w!=base.w||before.h!=base.h)throw runtime_error("Incorrect V5 image size");
    const char* names[]={"shadow.png","bounce.png","material.png"};
    for(int pass=0;pass<3;pass++){
        Paint paint(base,lines);
        if(pass==0)paint.cast();
        if(pass==1)paint.bounce();
        if(pass==2)paint.surfaces();
        auto& s=paint.layer;
        for(int i=0;i<int(base.v.size());i++){
            float alpha=s.alpha.v[i];int v=byteValue(alpha*255);
            if(v<2)v=0;
            s.ink.v[i]=v?round8(s.ink.v[i]*(1/alpha)):RGB{};
            s.alpha.v[i]=v/255.f;
            base.v[i]=round8(mix(base.v[i],s.ink.v[i],s.alpha.v[i]));
        }
        if(!proof)saveInk(s,dir/names[pass]);
    }
    Image out(base.w,base.h);long long blocked=0;
    for(int i=0;i<int(out.v.size());i++){
        float m=lines.alpha.v[i];
        out.v[i]=round8(mix(base.v[i],lines.ink.v[i],m));
        if(m==1.f&&(before.v[i]-out.v[i]).norm()>0)blocked++;
    }
    auto ref=readImage("../../Daniya/original.jpg"),old=reduce(before,4),now=reduce(out,4);
    if(ref.w!=now.w||ref.h!=now.h)throw runtime_error("Reference image mismatch");
    auto error=[](RGB p){return (abs(p.r)+abs(p.g)+abs(p.b))/3.;};
    double a=0,b=0,c=0;
    for(int i=0;i<ref.w*ref.h;i++){
        a+=error(old.v[i]-ref.v[i]);b+=error(now.v[i]-ref.v[i]);c+=error(now.v[i]-old.v[i]);
    }
    printf("MAE V5 %.4f V6 %.4f change %.4f opaque ink changes %lld\n",a/ref.v.size(),b/ref.v.size(),c/ref.v.size(),blocked);
    writeImage(now,dir/"thumb.png");inspect(out,dir/"focus.png");
    if(!proof){
        sheet(before,out,dir/"details.png");
        writeImage(base,dir/"color.png");writeImage(out,dir/"merged.png");
    }
    return 0;
}
int wmain(int argc,wchar_t** argv){
    Gdiplus::GdiplusStartupInput start;ULONG_PTR token;
    if(Gdiplus::GdiplusStartup(&token,&start,nullptr)!=Gdiplus::Ok)return 1;
    int code=1;try{code=run(argc,argv);}catch(const exception& e){fprintf(stderr,"Error: %s\n",e.what());}
    Gdiplus::GdiplusShutdown(token);return code;
}
