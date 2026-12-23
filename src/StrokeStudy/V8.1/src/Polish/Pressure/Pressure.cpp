#include "../Core.h"
struct P{
    float x=0,y=0;
    P operator+(P b)const{return {x+b.x,y+b.y};}
    P operator-(P b)const{return {x-b.x,y-b.y};}
    P operator*(float k)const{return {x*k,y*k};}
    float len()const{return sqrtf(x*x+y*y);}
    float dot(P b)const{return x*b.x+y*b.y;}
};
P unit(P p){return p*(1.f/max(.001f,p.len()));}
using Loop=vector<P>;

Loop regular(const Loop& p){
    // Equal arc-length samples remove the bias towards diagonal lines.
    vector<float> s{0};int n=int(p.size());
    for(int i=0;i<n;i++)s.push_back(s.back()+(p[(i+1)%n]-p[i]).len());
    int N=max(12,int(s.back()+.5f));
    Loop q;int k=0;
    for(int i=0;i<N;i++){
        float u=s.back()*i/N;
        while(k+1<n&&s[k+1]<=u)k++;
        q.push_back(mix(p[k],p[(k+1)%n],(u-s[k])/max(.00001f,s[k+1]-s[k])));
    }
    return q;
}


// Read the M C ... Z compound path written by the preceding pass.
vector<Loop> readCurves(fs::path path){
    ifstream f(path);string svg((istreambuf_iterator<char>(f)),{});
    auto begin=svg.find(" d=\"M");
    // A flat or very faint input can legitimately have no closed outlines.
    if(begin==string::npos && svg.find(" d=\"\"/>")!=string::npos)return {};
    if(begin==string::npos)throw runtime_error("Expected a V2 path");
    begin+=4;
    istringstream s(svg.substr(begin,svg.find('"',begin)-begin));
    vector<Loop> out;
    Loop q;P prev;char op;
    while(s>>op){
        if(op=='M'){s>>prev.x>>prev.y;q.clear();}
        else if(op=='C'){
            P k,l,d;s>>k.x>>k.y>>l.x>>l.y>>d.x>>d.y;
            int steps=max(3,int(ceilf((d-prev).len()*1.6f)));
            for(int i=0;i<steps;i++){
                float t=float(i)/steps,r=1-t;
                q.push_back(prev*(r*r*r)+k*(3*r*r*t)+l*(3*r*t*t)+d*(t*t*t));
            }
            prev=d;
        }else if(op=='Z'){if(q.size()>=3)out.push_back(regular(q));q.clear();}
        else throw runtime_error("Unsupported V2 curve");
        if(!s)throw runtime_error("Invalid V2 drawing");
    }
    if(out.empty())throw runtime_error("Missing paths");
    return out;
}

struct Cap{int i;P dir;float strength,width,extent;};
struct Brush{
    const Map& mask;
    const Image& art;
    int count=0,thin=0;
    float strength;
    float darkness(P p)const{return mask.sample(p.x-.5f,p.y-.5f);}
    float tone(P p)const{return art.sample(p.x-.5f,p.y-.5f).luma();}
    Loop draw(const Loop& q){
        int n=int(q.size());
        if(n<16)return q;
        auto idx=[&](int i){return (i%n+n)%n;};
        auto pt=[&](int i){return q[idx(i)];};
        vector<Cap> caps;
        vector<float> width(n),press(n);
        vector<P> normals(n);
        // At a free end, both contour arms point inward. Holes have the
        // opposite ink/white ordering and must not become pen strokes.
        for(int i=0;i<n;i++){
            P here=pt(i);
            int r=min(10,n/4);
            P a=pt(i-r),b=pt(i+r),mid=(a+b)*.5f;
            P tip=unit(here-mid);
            float agreement=unit(here-a).dot(unit(here-b));
            if(agreement<.19f||darkness(here-tip*2.7f)<.55f||darkness(here+tip*1.25f)>.4f)continue;
            if((pt(i-1)-here).dot(tip)>.001f||(pt(i+1)-here).dot(tip)>.001f)continue;
            if(darkness(mid)<.58f)continue;
            float span=(a-b).len();
            if(span<1.5f||span>12.5f)continue;
            int m=r;float W=span;
            for(int k=r+1;k<=min(65,n/3);k++){
                P u=pt(i-k),v=pt(i+k),center=(u+v)*.5f;
                if(darkness(center)<.49f||(u-v).len()>min(span*2.35f+1,17.f))break;
                if((here-center).dot(tip)<.67f*k)break;
                if(abs(unit(u-v).dot(tip))>.68f)break;
                m=k;W=max(W,(u-v).len());
            }
            float brisk=smooth((agreement-.12f)/.72f);
            float strengthAtTip=smooth((span-1.25f)/2.25f)*(.57f+.43f*brisk);
            float reach=min(float(m),max(16.f,5.5f*span+7)+smooth((m-25.f)/27.f)*20);
            if(m>r){
                P heading=unit(mid-(pt(i-m)+pt(i+m))*.5f);
                if(tip.dot(heading)>.8f)tip=unit(tip+heading*.36f);
            }
            caps.push_back({i,tip,strengthAtTip,W,reach});
        }
        // Width is measured across the actual ink, not between neighboring
        // strands. Modulate both sides from the same interior tone.
        for(int i=0;i<n;i++){
            P p=q[i],u=unit(pt(i+3)-pt(i-3)),v={u.y,-u.x};
            if(darkness(p+v)<darkness(p-v))v=v*(-1.f);
            normals[i]=v;
            float d=1;
            for(;d<18;d+=.5f)if(darkness(p+v*d)<.44f)break;
            width[i]=d;
            float light=clip((tone(p+v*(d*.5f))-65)/159);
            float narrow=smooth((d-1.3f)/3.f);
            float continuity=unit(pt(i)-pt(i-6)).dot(unit(pt(i+6)-pt(i)));
            float free=smooth((continuity-.15f)/.7f)*smooth((18-d)/4);
            float delta=(light-.34f)*.32f*d*.5f+.072f*(d-4.5f);
            press[i]=clip(delta,-.58f,1.36f)*narrow*free;
        }
        Loop body=q;vector<float> used(n);
        for(int i=0;i<n;i++){
            float sum=0,w=0;
            P p=q[i],v=normals[i];float d=width[i];
            for(int k=-15;k<=15;k++){
                float z=(16-abs(k))*clip(v.dot(normals[idx(i+k)]));
                sum+=z*press[idx(i+k)];w+=z;
            }
            float bend=unit(p-pt(i-7)).dot(unit(pt(i+7)-p));
            float shift=sum/max(w,.01f)*smooth((bend-.2f)/.64f)*smooth((d-1.6f)/1.8f);
            body[i]=p+v*(shift*strength);
        }
        Loop out=body;
        for(auto cap:caps){
            int i=cap.i;float extent=cap.extent;P dir=cap.dir;
            // A softened landing, a short pressure crest, then a longer
            // release on the paler end of the same stroke.
            float light=clip((tone(pt(i)-dir*3)-65)/157);
            // Continue smoothly through a narrow base; avoid moving a rounded corner.
            float longStroke=smooth((extent-10)/13);
            float gain=cap.strength*strength*(.54f+.46f*longStroke);
            float reach=extent*(.70f+light*.24f+.06f*longStroke);
            float extension=min(3.1f,.34f*cap.width+1.1f)*(.4f+.6f*longStroke);
            for(float z=extension;z>=.5f;z-=.5f)if(darkness(pt(i)+dir*(z+1))>.05f)extension=z-.5f;
            P tip=pt(i)+dir*extension;
            for(int j=0;j<=int(extent);j++){
                int a=idx(i-j),b=idx(i+j);
                float f=float(j)/reach;
                float weight=1-smooth((f-.3f)/.8f);
                P mid=(body[a]+body[b])*.5f;
                P rad=(body[a]-body[b])*.5f;
                float radius=rad.len();
                float u=smooth(f);
                P center;
                P line=tip-dir*(j*(1+extension/max(1.f,reach)));
                center=mix(line,mid,smooth(f*1.46f));
                float ramp=clip(f*(1.53f-.49f*light));
                ramp=ramp*(1.29f-.29f*ramp);
                float r=mix(min(radius,cap.width*.5f*ramp),radius,u);
                r+=radius*(.09f*smooth((f-.4f)/.23f)*smooth((1-f)/.25f));
                P along={-dir.y,dir.x};
                if(along.dot(rad)<0)along=along*(-1);
                P vr=unit(mix(along,unit(rad),smooth(f*2)))*r;
                for(int k:{a,b}){
                    float t=clip(weight*gain);
                    if(t<=used[k])continue;
                    P dest=k==a?center+vr:center-vr;
                    P delta=dest-body[k];
                    out[k]=body[k]+delta*(t*min(1.f,2.8f/max(.01f,delta.len())));
                    used[k]=t;
                }
            }
            count++;if(reach>=18)thin++;
        }
        // Restrain subpixel hooks created where two ribbon edges meet.
        for(int pass=0;pass<2;pass++){
            auto old=out;
            for(int i=0;i<n;i++){
                P tangent=unit(old[idx(i+3)]-old[idx(i-3)]);
                float w=smooth((unit(old[i]-old[idx(i-3)]).dot(unit(old[idx(i+3)]-old[i]))+.78f)/1.30f);
                P mid=(old[idx(i-3)]+old[idx(i+3)])*.5f;
                P drift=mid-old[i];drift=drift-tangent*tangent.dot(drift);
                out[i]=old[i]+drift*(.43f*w*min(1.f,1.f/max(.001f,drift.len())));
            }
        }
        return out;
    }
};
struct Pen {
    vector<vector<float>> rows;
    ofstream svg;
    int w,h;
    static const int S=4;
    int knots=0;
    Pen(int W,int H,fs::path path):rows(H*S),svg(path),w(W),h(H){
        svg<<fixed<<setprecision(2)<<"<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 "<<w<<" "<<h<<"\" width=\""<<w<<"\" height=\""<<h<<"\">\n<path fill=\"#1c1820\" fill-rule=\"evenodd\" d=\"";
    }
    void line(P a,P b){
        if(a.y>b.y)swap(a,b);
        int lo=max(0,int(ceilf(a.y*S-.5f))),hi=min(h*S,int(ceilf(b.y*S-.5f)));
        for(int j=lo;j<hi;j++)rows[j].push_back(a.x+(b.x-a.x)*((j+.5f)/S-a.y)/(b.y-a.y));
    }
    void pt(P p){svg<<p.x<<' '<<p.y<<' ';}
    void draw(const Loop& q){
        int n=int(q.size());Loop nodes;
        auto at=[&](int i){return q[(i+n)%n];};
        for(int i=0;i<n;){
            nodes.push_back(at(i));int j=min(i+10,n);
            for(;j>i+2;j--){
                P u=unit(at(j)-at(i));float deviation=0;
                for(int k=i+1;k<j;k++){P v=at(k)-at(i);deviation=max(deviation,abs(v.x*u.y-v.y*u.x));}
                if(deviation<.16f)break;
            }
            i=j;
        }
        int m=int(nodes.size());knots+=m;
        svg<<"M";pt(nodes[0]);
        for(int i=0;i<m;i++){
            P a=nodes[(i+m-1)%m],b=nodes[i],c=nodes[(i+1)%m],d=nodes[(i+2)%m];
            float length=(c-b).len();
            P k=b+unit(unit(b-a)+unit(c-b))*(length*.33f*smooth((unit(b-a).dot(unit(c-b))+.90f)/.86f));
            P l=c-unit(unit(c-b)+unit(d-c))*(length*.33f*smooth((unit(c-b).dot(unit(d-c))+.90f)/.86f));
            svg<<"C";pt(k);pt(l);pt(c);
            int steps=max(3,int(length));P prev=b;
            for(int j=1;j<=steps;j++){
                float t=float(j)/steps,s=1-t;
                P p=b*(s*s*s)+k*(3*s*s*t)+l*(3*s*t*t)+c*(t*t*t);
                line(prev,p);prev=p;
            }
        }
        svg<<"Z\n";
    }
    Map render(){
        svg<<"\"/></svg>";svg.close();
        printf("Bezier segments %d\n",knots);
        Map dst(w,h);
        for(int y=0;y<h*S;y++){
            auto& r=rows[y];sort(r.begin(),r.end());
            if(r.size()%2)throw runtime_error("Unpaired winding");
            for(size_t j=0;j<r.size();j+=2){
                float a=max(0.f,r[j]),b=min(float(w),r[j+1]);
                for(int x=int(a);x<b;x++)dst(x,y/S)+=max(0.f,min(b,x+1.f)-max(a,float(x)))/S;
            }
        }
        return dst;
    }
};

// Match only the average color of an existing stroke footprint. Never
// change the clean paper layer or the new width profile during this step.
void balance(Sep& ink, Image& out,const Image& base,const Image& src){
    if(src.w*4!=out.w||src.h*4!=out.h)return;
    auto lo=reduce(out,4);
    for(int i=0;i<src.w*src.h;i++)lo.v[i]=src.v[i]-lo.v[i];
    auto round8=[](RGB c){return RGB{float(byteValue(c.r)),float(byteValue(c.g)),float(byteValue(c.b))};};
    #pragma omp parallel for
    for(int y=0;y<out.h;y++)for(int x=0;x<out.w;x++){
        float a=ink.alpha(x,y);if(a<=.001f)continue;
        RGB delta=lo.sample((x+.5f)*.25f-.5f,(y+.5f)*.25f-.5f);
        float k=.78f*min(1.f,14.f/max(.01f,sqrtf(delta.norm())));
        ink.ink(x,y)=round8(ink.ink(x,y)+delta*k);
        out(x,y)=round8(mix(base(x,y),ink.ink(x,y),a));
    }
}

// Only transfer pressure in a small neighborhood of a vector stroke.
// The underpainting is shared with V1, existing pigment with V2.
Image tintPressure(const Image& base,const Image& before,Sep& ink,const Map& old,const Map& now){
    int w=old.w,h=old.h;Image result=before;
    Sep saved=ink;
    #pragma omp parallel for
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        float m=now(x,y),oldM=old(x,y);
        float alpha=saved.alpha(x,y);
        if(m<.001f&&oldM<.001f&&alpha<.03f)continue;
        float peak=0,nearby=0;RGB sum{};float den=.00001f;
        float delta=0,paint=0;
        for(int j=-2;j<=2;j++)for(int i=-2;i<=2;i++){
            float d=i*i+j*j;
            float weight=1/(1+d);
            float a=saved.alpha.edge(x+i,y+j);
            sum=sum+saved.ink.edge(x+i,y+j)*(sq(a)*weight);den+=sq(a)*weight;
            peak=max(peak,a*weight*min(1+d,3.f));
            nearby=max(nearby,now.edge(x+i,y+j));
            float g=(i==0?.64f:abs(i)==1?.16f:.02f)*(j==0?.64f:abs(j)==1?.16f:.02f);
            delta+=g*(now.edge(x+i,y+j)-old.edge(x+i,y+j));
            paint+=g*now.edge(x+i,y+j);
        }
        if(nearby<.01f&&oldM<.01f)continue;
        RGB p=base(x,y),c=before(x,y),original=saved.ink(x,y);
        RGB around=mix(bound(p-gray(39)),sum*(1/den),smooth((den-.01f)/.34f));
        RGB next=mix(around,original,smooth((alpha-.03f)/.33f)*.89f);
        float vivid=clip((max({p.r,p.g,p.b})-min({p.r,p.g,p.b})-30)/70);
        float diff=sqrtf((p-c).norm());
        float gain=.72f-.22f*vivid;
        float dst=clip(alpha+gain*delta*max(.39f,peak));
        dst=mix(dst,peak*paint,.19f*nearby*(1-.72f*vivid));
        RGB z=mix(p,next,dst);
        float shift=sqrtf((z-c).norm());
        float amt=min(1.f,(10+17*smooth(diff/60))/(shift+.0001f));
        float a=mix(alpha,dst,amt);
        RGB pigment=(original*(alpha*(1-amt))+next*(dst*amt))*(1/max(.001f,a));
        auto quant=[](RGB c){return RGB{float(byteValue(c.r)),float(byteValue(c.g)),float(byteValue(c.b))};};
        ink.ink(x,y)=quant(pigment);
        ink.alpha(x,y)=byteValue(a*255)/255.f;
        result(x,y)=quant(mix(p,ink.ink(x,y),ink.alpha(x,y)));
    }
    return result;
}

void study(const Image& a,const Image& b,const Image& c,const Image& d,fs::path path){
    if(a.w!=3544||a.h!=7680)return;
    vector<Rect> regions={{267,491,113,69},{544,524,113,76},{603,412,113,96},{357,836,113,90}};
    const int K=3;
    Image page(4*113*K+24,(69+76+96+90)*K+24);
    fill(page.v.begin(),page.v.end(),RGB{237,235,232});int top=0;
    for(auto r:regions){
        int start=0;
        for(auto layer:{&a,&b,&c,&d}){
            for(int j=0;j<r.h*K;j++)for(int i=0;i<r.w*K;i++){
                RGB val{};
                for(int k=0;k<2;k++)for(int l=0;l<2;l++)
                    val=val+layer->sample(r.x*4+(i+.25f+l*.5f)*4/K-.5f,r.y*4+(j+.25f+k*.5f)*4/K-.5f)*.25f;
                page(i+start,j+top)=val;
            }
            start+=113*K+8;
        }
        top+=r.h*K+8;
    }
    writeImage(page,path);
}
void report(const Image& c,const Image& ref){
    Image lo=reduce(c,4);if(lo.w!=ref.w||lo.h!=ref.h)return;
    double err=0;
    for(int i=0;i<lo.w*lo.h;i++){
        RGB d=lo.v[i]-ref.v[i];err+=abs(d.r)+abs(d.g)+abs(d.b);
    }
    printf("Downsample RGB MAE %.4f\n",err/(3.*lo.v.size()));
}

int run(int argc,wchar_t** argv){
    if(argc!=3&&argc!=5){puts("Pressure.exe original_layers new_directory [color reference]");return 1;}
    fs::path dir=argv[2],src=argv[1];
    if(fs::exists(dir)&&!fs::is_empty(dir))throw runtime_error("Choose new directory");
    fs::create_directories(dir);
    auto art=readImage(src/"lineart.png"),original=readImage(src/"merged.png");
    int w=art.w,h=art.h;
    if(w!=original.w||h!=original.h||w%2||h%2)throw runtime_error("Incompatible layer dimensions");
    Map mask(w,h);
    for(int i=0;i<w*h;i++)mask.v[i]=clip((255-art.v[i].luma())/229);
    auto loops=readCurves(src/"curves.svg");
    Pen pen(w,h,dir/"curves.svg");
    Brush brush{mask,original,0,0,1.f};
    for(auto& p:loops)pen.draw(brush.draw(p));
    printf("Processed %d contour caps; %d long tapers\n",brush.count,brush.thin);
    auto coverage=pen.render();
    Image view(w,h);
    for(size_t i=0;i<coverage.v.size();i++)view.v[i]=mix(gray(255),RGB{28,24,32},coverage.v[i]);
    writeImage(reduce(view,4),dir/"preview.png");
    compare(art,view,dir/"details.png");
    auto ink=readInk(src/"ink.png");
    auto base=readImage(argc==5?fs::path(argv[3]):src/"../../Daniya/color.png");
    if(ink.ink.w!=w||ink.ink.h!=h||base.w!=w||base.h!=h)throw runtime_error("Layer sizes do not match");
    auto result=tintPressure(base,original,ink,mask,coverage);

    auto reference=argc==5?fs::path(argv[4]):src/"../../../Daniya/original.jpg";
    if(fs::exists(reference)){
        auto ref=readImage(reference);report(original,ref);report(result,ref);balance(ink,result,base,ref);report(result,ref);
    }
    study(art,view,original,result,dir/"study.png");
    compare(original,result,dir/"tones.png");
    writeImage(view,dir/"lineart.png");writeImage(result,dir/"merged.png");
    saveInk(ink,dir/"ink.png");
    writeImage(reduce(result,4),dir/"thumb.png");
    return 0;
}
int wmain(int argc,wchar_t** argv){
    Gdiplus::GdiplusStartupInput start;ULONG_PTR token;
    if(Gdiplus::GdiplusStartup(&token,&start,nullptr)!=Gdiplus::Ok)return 1;
    int code=1;
    try{code=run(argc,argv);}catch(const exception& e){fprintf(stderr,"Error: %s\n",e.what());}
    Gdiplus::GdiplusShutdown(token);return code;
}
