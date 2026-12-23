#include "../Polish/Core.h"
float ease(float x,float a,float b){return smooth((x-a)/(b-a));}
Image crop7(const Image& a,int x,int y,int w,int h){
    Image out(w,h);
    for(int j=0;j<h;j++)for(int i=0;i<w;i++)out(i,j)=a(x+i,y+j);
    return out;
}
const int X=1160,Y=4440,W=1480,H=1840;
// Positions are in 4x pixels, relative to the V6 reference crop.
// Premultiplied strokes are resolved to a single transparent PNG after drawing.
struct Pen{
    const Image& base;
    Sep layer{Image(W,H),Map(W,H)};
    int count=0,active=0;
    Pen(const Image& a,const Image& j):base(a),jpg(j){}
    const Image& jpg;
    bool chainMode=false;
    bool cleanRing=false;
    int removedHighlights=0;
    struct Sample {float x,y,w,s,quality=0,weight=0;};
    // Check the proposed stroke in an orthogonal cross-section, in each scale separately.
    // A bright patch bordered on one side only is not sufficient to ink a dark line on metal.
    float evidence(const Image& im,float scale,float x,float y,float nx,float ny,bool shine) const{
        auto read=[&](float d,float u=0.f){
            return im.sample((x+d*nx-u*ny+.5f)*scale-.5f,(y+d*ny+u*nx+.5f)*scale-.5f);
        };
        float best=0;
        for(float shift:{-3.f,0.f,3.f}){
            auto c=read(shift);float l=c.luma();
            float a=(read(shift-8).luma()+read(shift-13).luma())*.5f;
            float b=(read(shift+8).luma()+read(shift+13).luma())*.5f;
            float diff=abs(read(shift,-6).luma()-read(shift,6).luma());
            float contrast=abs(a-b);
            float sign=shine?-1.f:1.f;
            float lo=min((a-l)*sign,(b-l)*sign),hi=max((a-l)*sign,(b-l)*sign);
            float ridge=max(0.f,min(lo*1.45f,(lo+hi)*.5f));
            float score=ease(ridge,1.2f,10.f);
            float edge=ease(contrast,5,24)*ease(hi,3,14);
            float orient=.35f+.65f*ease((contrast+ridge*2+1)/(diff+2),.62f,2.2f);
            if(chainMode&&!shine){
                // Keep the edge of a genuinely dark link; leave interior gradients alone.
                edge*=ease(l,150,83);
                score*=ease(l,198,123);
            }
            if(shine) edge*=.85f;
            best=max(best,max(score,edge)*orient*(1-.048f*abs(shift)));
        }
        return best;
    }
    void validate(vector<Sample>& v,RGB ink) {
        int n=int(v.size());
        bool shine=ink.luma()>180;
        for(int i=0;i<n;i++){
            auto& p=v[i];
            const auto& a=v[max(0,i-12)];const auto& b=v[min(n-1,i+12)];
            float x=b.x-a.x,y=b.y-a.y,len=max(.001f,sqrtf(x*x+y*y));
            float raw=evidence(jpg,.25f,p.x,p.y,-y/len,x/len,shine);
            float ref=evidence(base,1,p.x,p.y,-y/len,x/len,shine);
            p.quality=sqrtf(raw*ref)*.84f+ref*.16f;
        }
        // Average by arc length, not knot number. Short gaps can borrow support
        // from both ends. A long unsupported bridge cannot.
        auto average=[&](int i,float range,bool second){
            float total=0,val=0;
            for(int k=i;k>=0&&v[i].s-v[k].s<range;k--){
                float w=range-(v[i].s-v[k].s);
                val+=w*(second?v[k].weight:v[k].quality);total+=w;
            }
            for(int k=i+1;k<n&&v[k].s-v[i].s<range;k++){
                float w=range-(v[k].s-v[i].s);
                val+=w*(second?v[k].weight:v[k].quality);total+=w;
            }
            return val/max(.01f,total);
        };
        float mean=0,peak=0;
        for(int i=0;i<n;i++){
            float a=average(i,25,false);
            v[i].weight=ease(a,.19f,.665f);mean+=a;peak=max(peak,a);
        }
        mean/=n;
        float whole=ease(peak,.23f,.55f)*(chainMode&&!shine?ease(mean,.39f,.57f):ease(mean,.25f,.49f));

        // An unsupported approach to a sharp turn often leaves a hook. Shorten the stroke
        // to the turn itself unless both legs are independently supported.
        for(int i=0;i<n;i++){
            int l=i,r=i;
            while(l>0&&v[i].s-v[l].s<29)l--;
            while(r+1<n&&v[r].s-v[i].s<29)r++;
            float u=v[i].x-v[l].x,t=v[i].y-v[l].y;
            float a=v[r].x-v[i].x,b=v[r].y-v[i].y;
            float dot=(u*a+t*b)/max(.01f,hypotf(u,t)*hypotf(a,b));
            float turn=ease(dot,.87f,.39f)*ease(v[i].s-v[l].s,9,24)*ease(v[r].s-v[i].s,9,24);
            float two=min(v[l].weight,v[r].weight);
            v[i].quality=average(i,13,true)*whole*(1-turn*(1-two));
        }
        for(int i=0;i<n;i++)v[i].weight=v[i].quality;
        float total=0;
        for(int i=0;i<n;i++){v[i].quality=average(i,12,true);total+=v[i].quality;}
        if(total/n<.055f)for(auto& p:v)p.quality=0;
        else ++active;
    }

    void dab(int i,int j,RGB col,float a){
        RGB bg=base(i,j);
        // Don't double the heaviest strokes. Keep specular lines clear of almost-black edges.
        a*=col.luma()<180?(.22f+.78f*ease(bg.luma(),30,118)):(.32f+.68f*ease(bg.luma(),30,83));
        // In bright metal preserve glints without adding dark cuts across them.
        if(chainMode&&col.luma()<150) a*=.25f+.75f*ease(bg.luma(),210,104);
        if(a<.0001f)return;
        layer.ink(i,j)=mix(layer.ink(i,j),col,a);
        layer.alpha(i,j)=mix(layer.alpha(i,j),1.f,a);
    }
    struct Point{float x,y,w;};
    using Curve=initializer_list<Point>;
    void path(RGB col,float amount,float hardness,initializer_list<Point> knots){
        ++count;vector<Point> p(knots);
        // V8.1: the cyan stroke on the right of the upper link has no source
        // counterpart. Match its exact geometry so other glints are unaffected.
        if(cleanRing && chainMode && col.r==167 && col.g==252 && col.b==255 &&
           p.size()==3 && p[0].x==844 && p[0].y==827 && p[1].x==868 &&
           p[1].y==796 && p[2].x==870 && p[2].y==754){
            ++removedHighlights;
            return;
        }
        float left=1e4f,top=left,right=0,bottom=0;
        for(auto& q:p){
            left=min(left,q.x-q.w);right=max(right,q.x+q.w);
            top=min(top,q.y-q.w);bottom=max(bottom,q.y+q.w);}
        int l=max(0,int(left)-16),t=max(0,int(top)-16),r=min(base.w,int(right)+17),b=min(base.h,int(bottom)+17);
        if(l>=r||t>=b)return;
        Map mark(r-l,b-t);vector<Sample> samples;float arc=0;
        for(int k=1;k<(int)p.size();k++){
            auto A=p[max(0,k-2)],B=p[k-1],C=p[k],D=p[min(k+1,int(p.size())-1)];
            float len=sqrtf(sq(B.x-C.x)+sq(B.y-C.y));
            int n=max(3,int(len/.33f));
            for(int s=0;s<=n;s++){
                float u=float(s)/n;
                auto curve=[u](float a,float b,float c,float d){
                    return b+((c-a)+(a*2-b*5+c*4-d+(b*3-a-c*3+d)*u)*u)*(.5f*u);
                };
                float x=curve(A.x,B.x,C.x,D.x),y=curve(A.y,B.y,C.y,D.y),w=curve(A.w,B.w,C.w,D.w);
                if(!samples.empty())arc+=hypotf(x-samples.back().x,y-samples.back().y);
                samples.push_back({x,y,w,arc});
            }
        }
        validate(samples,col);
        for(auto pt:samples){
                float g=pt.quality;
                if(g<.012f)continue;
                float x=pt.x,y=pt.y,w=pt.w*(.5f+.5f*sqrtf(g));
                if(w<=.02f)continue;
                float cut=max(0.f,w*hardness-.36f),out=w+.55f;
                for(int j=max(t,int(y-out));j<min(b,int(y+out)+1);j++){
                    float yy=sq(y-j);
                    for(int i=max(l,int(x-out));i<min(r,int(x+out)+1);i++){
                        float dd=yy+sq(x-i);if(dd>=out*out)continue;
                        float &m=mark(i-l,j-t);
                        m=max(m,(1-ease(sqrtf(dd),cut,out))*min(w,1.f)*g);
                    }
                }
        }
        for(int j=t;j<b;j++)for(int i=l;i<r;i++)if(mark(i-l,j-t)>0)
            dab(i,j,col,mark(i-l,j-t)*amount);
    }

    void gold(Curve k,float s=.78f){path({122,82,46},s,.68f,k);}
    void ochre(Curve k,float s=.80f){path({191,134,61},s,.74f,k);}
    void glint(Curve k,float s=.92f){path({255,248,201},s,.68f,k);}
    void dark(Curve k,float s=.86f){path({36,30,47},s,.69f,k);}
    void blue(Curve k,float s=.70f){path({47,62,91},s,.62f,k);}
    void frost(Curve k,float s=.92f){path({244,255,255},s,.64f,k);}
    void cyan(Curve k,float s=.85f){path({167,252,255},s,.72f,k);}
    void silver(Curve k,float s=.78f){path({96,105,133},s,.62f,k);}

#include "Candidates.h"
#include "RingClean.h"
int run(int argc,wchar_t **argv){
    const bool clean=argc==3 && wstring(argv[2])==L"--clean-ring";
    if(argc!=2&&!clean){puts("V8.exe new_folder [--clean-ring]");return 1;}
    fs::path dir=argv[1];if(fs::exists(dir)&&!fs::is_empty(dir))throw runtime_error("Need a new output folder");
    auto src=readImage("../Illumination/Daniya/merged.png");if(src.w!=3544||src.h!=7680)throw runtime_error("V6 dimensions mismatch");
    fs::create_directories(dir);auto old=crop7(src,X,Y,W,H);
    auto orig=readImage("../../Daniya/original.jpg");if(orig.w!=886||orig.h!=1920)throw runtime_error("JPG dimensions mismatch");
    auto jpg=crop7(orig,X/4,Y/4,W/4,H/4);
    Pen p(old,jpg);p.cleanRing=clean;p.bow();p.tails();p.setting();p.chainMode=true;p.chain();
    if(clean){
        if(p.removedHighlights!=1)throw runtime_error("Expected exactly one upper-link correction");
        polishRingSurface(old,p.layer);
    }
    auto& s=p.layer;int n=0;
    for(int j=0;j<H;j++)for(int i=0;i<W;i++){
        float a=s.alpha(i,j);int v=byteValue(255*a);
        if(v<2){s.alpha(i,j)=0;continue;}
        RGB c=bound(s.ink(i,j)*(1/a));
        s.ink(i,j)=c={float(byteValue(c.r)),float(byteValue(c.g)),float(byteValue(c.b))};
        s.alpha(i,j)=v/255.f;
        RGB q=mix(old(i,j),c,s.alpha(i,j));
        src(X+i,Y+j)=q={float(byteValue(q.r)),float(byteValue(q.g)),float(byteValue(q.b))};
        n+=(old(i,j)-q).norm()>0;
    }
    printf("Strokes %d, retained in part or fully %d, changed pixels %d\n",p.count,p.active,n);
    auto now=crop7(src,X,Y,W,H);
    if(clean)checkAndPreview(now,old,dir);
    auto v7=readImage("../Inlay/Daniya/focus.png");
    auto triptych=[&](const Image& first,const Image& second,const Image& third){
        Image panel(3*400+2*9,2*390+9);
        fill(panel.v.begin(),panel.v.end(),RGB{34,39,57});
        int pos=0;
        for(auto a:{&first,&second,&third}){
            for(int row=0;row<2;row++)
            for(int j=0;j<390;j++)for(int i=0;i<400;i++){
                int u=row==0?155+i:650+i, v=row==0?306+j:1240+j;
                panel(i+pos*409,j+row*399)=(*a)(u,v);
            }
            pos++;
        }
        writeImage(panel,dir/"details.png");
    };
    triptych(old,v7,now);

    if(dir.wstring().find(L"Proof")==0)return 0;
    writeImage(now,dir/"focus.png");
    Sep film{Image(src.w,src.h),Map(src.w,src.h)};
    for(int j=0;j<H;j++)for(int i=0;i<W;i++){
        film.ink(i+X,j+Y)=s.ink(i,j);
        film.alpha(i+X,j+Y)=s.alpha(i,j);
    }
    saveInk(film,dir/"inlay.png");
    writeImage(src,dir/"merged.png");
    auto a=reduce(v7,2),b=reduce(now,2);Image sheet(W+12,H/2);fill(sheet.v.begin(),sheet.v.end(),RGB{37,43,60});
    for(int j=0;j<a.h;j++)for(int i=0;i<a.w;i++){sheet(i,j)=a(i,j);sheet(i+a.w+12,j)=b(i,j);}
    writeImage(sheet,dir/"compare.png");
    // Display the same region as the 40% screenshot.
    Image overview(1416,976);
    for(int j=0;j<overview.h;j++)for(int i=0;i<overview.w;i++){
        float x=(i+.5f)*2.5f-.5f,y=4200+(j+.5f)*2.5f-.5f;
        RGB sum{};
        for(int k=-1;k<=1;k++)for(int l=-1;l<=1;l++)sum=sum+src.sample(x+k*.79f,y+l*.79f);
        overview(i,j)=sum*(1.f/9);
    }
    writeImage(overview,dir/"preview.png");
    return 0;
}
int wmain(int argc,wchar_t** argv){
    Gdiplus::GdiplusStartupInput start;ULONG_PTR token;
    if(Gdiplus::GdiplusStartup(&token,&start,nullptr)!=Gdiplus::Ok)return 1;
    int code=1;try{code=run(argc,argv);}catch(const exception& e){fprintf(stderr,"Error: %s\n",e.what());}
    Gdiplus::GdiplusShutdown(token);return code;
}
