#include "Core.h"
struct P{
    float x=0,y=0;
    P operator+(P b)const{return {x+b.x,y+b.y};}
    P operator-(P b)const{return {x-b.x,y-b.y};}
    P operator*(float k)const{return {x*k,y*k};}
    float len()const{return sqrtf(x*x+y*y);}
    float dot(P b)const{return x*b.x+y*b.y;}
};
P unit(P p){return p*(1.f/max(.001f,p.len()));}
Map prep(const Image& art,const Image& orig,const Image& t){
    Map a(art.w,art.h),b(art.w,art.h);
    for(size_t i=0;i<a.v.size();i++)a.v[i]=(255-art.v[i].r)/234;
    // Pick up color boundaries that do not read as dark ridges.
    #pragma omp parallel for
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        float v=a(x,y);
        b(x,y)=v;
        if(v>.6f)continue;
        auto n=normal(t,x,y);
        if(n.q<.33f)continue;
        auto z=[&](float u){return orig.sample(x+u*n.x,y+u*n.y).luma();};
        float l=z(-7),r=z(7),contrast=abs(r-l);
        if(contrast<35)continue;
        float diff=abs(z(2)-z(-2)),s=diff/contrast;
        if(s<.27f)continue;
        float exclusion=0;
        for(int j=-8;j<=8;j+=2)exclusion=max(exclusion,a.sample(x+n.x*j,y+n.y*j)*(1-.05f*abs(j)));
        float frac=(z(0)-l)/(r-l);
        float delta=abs(frac-(r>l?.38f:.62f))*4/s;
        float e=smooth((2.36f-delta)/1.38f)*smooth((contrast-35)/48)*smooth((n.q-.33f)/.48f)
            *smooth((s-.27f)/.38f)*(1-smooth((exclusion-.15f)/.55f));
        b(x,y)=max(v,e*.91f);
    }
    swap(a,b);
    // Extend only if two tangents point toward one another. Sample along flow.
    int count=0;
    #pragma omp parallel for reduction(+:count)
    for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
        float v=a(x,y);b(x,y)=v;auto n=normal(t,x,y);
        if(v>.7f||n.q<.13f)continue;
        float best=0;
        for(float step:{4.f,7.f,10.f,14.f}){
            float joint=1;
            for(int sign:{-1,1}){
                float u=x+sign*step*n.y,w=y-sign*step*n.x;
                auto g=normal(t,int(u),int(w));
                float m=abs(g.x*n.x+g.y*n.y);
                float weight=smooth((m-.89f)/.1f)*smooth((g.q-.15f)/.45f);
                joint=min(joint,a.sample(u,w)*weight);
            }
            best=max(best,joint*(1-.015f*step));
        }
        b(x,y)=max(v,best*smooth((n.q-.13f)/.5f));
        if(v<.37f&&b(x,y)>.43f)count++;
    }
    printf("Supported bridge pixels: %d\n",count);swap(a,b);
    // Edge-aligned averaging regularizes width without blurring across the line.
    for(int pass=0;pass<2;pass++){
        #pragma omp parallel for
        for(int y=0;y<a.h;y++)for(int x=0;x<a.w;x++){
            auto n=normal(t,x,y);float v=a(x,y);
            float total=1,sum=v;
            if(n.q>.1f)for(float u:{-7.f,-4.f,-2.f,2.f,4.f,7.f}){
                auto g=normal(t,int(x-n.y*u*.5f),int(y+n.x*u*.5f));
                float turn=(g.y*n.x-g.x*n.y)*(n.x*g.x+n.y*g.y);
                float w=1/(1+.042f*u*u);
                total+=w;
                sum+=w*a.sample(x-u*(n.y+n.x*turn),y+u*(n.x-n.y*turn));
            }
            b(x,y)=mix(v,sum/total,.88f*smooth(n.q*1.42f));
        }
        swap(a,b);
    }
    return a;
}
// Trace oriented marching squares on a white one-pixel border.
// Each directed intersection is visited once, including interior holes.
struct Edge{int b=-1;P p;};
using Loop=vector<P>;
vector<Loop> paths(const Map& a,float level){
    int w=a.w,h=a.h;
    auto idx=[&](int x,int y,int o){return 2*((y+1)*(w+2)+x+1)+o;};
    auto v=[&](int x,int y){return x<0||y<0||x>=w||y>=h?0.f:a(x,y);};
    vector<Edge> e(2*(w+2)*(h+2));
    vector<int> starts;
    for(int y=-1;y<h;y++)for(int x=-1;x<w;x++){
        float s[]={v(x,y),v(x+1,y),v(x+1,y+1),v(x,y+1)};
        int code=(s[0]>level)+2*(s[1]>level)+4*(s[2]>level)+8*(s[3]>level);
        if(code==0||code==15)continue;
        int ids[]={idx(x,y,0),idx(x+1,y,1),idx(x,y+1,0),idx(x,y,1)};
        P p[]={{x+.5f,y+.5f},{x+1.5f,y+.5f},{x+1.5f,y+1.5f},{x+.5f,y+1.5f}};
        for(int i=0;i<4;i++){
            int j=(i+1)&3;
            if(s[i]<=level||s[j]>level)continue;
            int k=j;
            if((code==5||code==10)&&(s[0]+s[1]+s[2]+s[3]<4*level))k=(i+3)&3;
            else while(s[(k+1)&3]<=level)k=(k+1)&3;
            e[ids[i]]={ids[k],mix(p[i],p[j],(level-s[i])/(s[j]-s[i]))};
            starts.push_back(ids[i]);
        }
    }
    int dropped=0;vector<Loop> loops;
    for(int i:starts){
        if(e[i].b<0)continue;
        Loop pts;int j=i;
        do{
            Edge& z=e[j];if(z.b<0)throw runtime_error("Non-closed path");
            pts.push_back(z.p);j=z.b;z.b=-1;
        }while(j!=i);
        float length=0;double area=0;P prev=pts.back();
        for(auto p:pts){length+=(p-prev).len();area+=double(p.x-prev.x)*(p.y+prev.y);prev=p;}
        if(length<23||abs(area)<21||(length<38&&abs(area)<91)){dropped++;continue;}
        loops.push_back(move(pts));
    }
    printf("Contours %zu, removed flecks %d\n",loops.size(),dropped);
    return loops;
}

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

// A narrow cap has two contour arms pointing back along the same stroke.
// Join facing caps only when a smooth continuation is plausible for both.
struct Tip{P p,d;float r;int peer=-1;float cost=1e6f;};
void join(Map& mask,const vector<Loop>& loops,const Image& orig){
    vector<Tip> tips;
    for(auto& loop:loops){
        auto q=regular(loop);int n=int(q.size());if(n<21)continue;
        auto at=[&](int i){return q[(i+2*n)%n];};
        for(int i=0;i<n;i++){
            P p=at(i),left=at(i-8),right=at(i+8);
            P mid=(left+right)*.5f,axis=unit(p-mid);
            if((p-mid).len()<5.35f||(left-right).len()>7.8f)continue;
            if(mask.sample(mid.x-.5f,mid.y-.5f)<.32f)continue;
            if((at(i-1)-p).dot(axis)>.01f||(at(i+1)-p).dot(axis)>.01f)continue;
            if((at(i-3)-p).dot(axis)>-.65f||(at(i+3)-p).dot(axis)>-.65f)continue;
            float radius=clip((left-right).len()*.46f,.92f,3.4f);
            tips.push_back({p,axis,radius});
        }
    }
    for(int i=0;i<int(tips.size());i++)for(int j=0;j<i;j++){
        auto& a=tips[i];auto& b=tips[j];P delta=b.p-a.p;
        float d=delta.len();if(d<1.1f||d>56.f)continue;
        P u=unit(delta);
        float ax=a.d.dot(u),bx=-b.d.dot(u);
        if(min(ax,bx)<.76f+d*.0031f||a.d.dot(b.d)>-.68f-d*.0038f)continue;
        if(max(a.r,b.r)>min(a.r,b.r)*2.35f)continue;
        int blocked=0;float evidence=0;
        for(int k=1;k<10;k++){
            P p=mix(a.p,b.p,k*.1f)-P{.5f,.5f},v={u.y*5,-u.x*5};
            if(mask.sample(p.x,p.y)>.4f)blocked++;
            float c=orig.sample(p.x,p.y).luma();
            float l=orig.sample(p.x+v.x,p.y+v.y).luma(),r=orig.sample(p.x-v.x,p.y-v.y).luma();
            evidence+=clip((max(l,r)-c)/15);
        }
        if(blocked>0||(d>20&&evidence<2.75f))continue;
        float cost=d+(2-ax-bx)*34+abs(a.r-b.r)*2;
        if(cost<a.cost){a.cost=cost;a.peer=j;}
        if(cost<b.cost){b.cost=cost;b.peer=i;}
    }
    int added=0;
    for(int i=0;i<int(tips.size());i++){
        auto a=tips[i];if(a.peer<=i)continue;
        auto b=tips[a.peer];if(b.peer!=i)continue;
        float d=(a.p-b.p).len();
        P chord=unit(b.p-a.p);
        if(d>12){
            a.d=unit(mix(a.d,chord,.63f));b.d=unit(mix(b.d,chord*(-1),.63f));
        }
        P from=a.p-a.d*2,to=b.p-b.d*2;
        for(int j=0;j<=int(d*2+12);j++){
            float t=float(j)/int(d*2+12),s=1-t;
            P p=from*(s*s*s)+(a.p+a.d*(d*.28f))*(3*t*s*s)+(b.p+b.d*(d*.28f))*(3*s*t*t)+to*(t*t*t);
            float width=clip(mix(a.r,b.r,t)*(.82f-.51f*s*t),.84f,2.32f);
            for(int y=max(0,int(p.y)-4);y<min(mask.h,int(p.y)+5);y++)
                for(int x=max(0,int(p.x)-4);x<min(mask.w,int(p.x)+5);x++)
                    mask(x,y)=max(mask(x,y),clip((width+.71f-(P{x+.5f,y+.5f}-p).len())*.75f));
        }
        added++;
    }
    printf("Joined %d facing cap pairs\n",added);
}
// Reduce wide bands a little while leaving fine tips alone. Dark interiors
// lie on the left of the oriented boundary in image coordinates.
Loop inset(Loop p,const Map& mask){
    int n=int(p.size());Loop q=p;vector<float> width(n);
    for(int i=0;i<n;i++){
        auto at=[&](int j){return p[(i+n+j)%n];};
        P t=unit(at(3)-at(-3));P u={t.y,-t.x};
        P z=p[i]-P{.5f,.5f};
        if(mask.sample(z.x+u.x,z.y+u.y)<mask.sample(z.x-u.x,z.y-u.y))u=u*(-1.f);
        float extent=0;
        for(int k=1;k<=12;k++){
            if(mask.sample(z.x+u.x*k,z.y+u.y*k)<.33f)break;
            extent+=1;
        }
        float k=smooth((extent-3)/7);
        float cosTurn=unit(at(0)-at(-5)).dot(unit(at(5)-at(0)));
        width[i]=(.12f+1.01f*k)*smooth((cosTurn+.25f)/1.06f);
        q[i]=u;
    }
    for(int i=0;i<n;i++){
        float w=0;
        for(int j=-5;j<=5;j++)w+=width[(i+n+j)%n]*(6-abs(j))/36;
        P v=unit(p[i]-p[(i+n-5)%n]),b=unit(p[i]-p[(i+5)%n]);
        float tip=smooth((v.dot(b)-.39f)/.55f);
        P offset=unit(v+b)*(.92f*tip);
        q[i]=p[i]+q[i]*(w*(1-tip))+offset;
    }
    return q;
}
Loop fair(Loop q){
    int n=int(q.size());Loop initial=q;
    for(int pass=0;pass<3;pass++){
        Loop next=q;
        for(int i=0;i<n;i++){
            auto at=[&](int j){return q[(i+n+j)%n];};
            auto kernel=[&](int r){
                P p=at(0)*float(r+1);
                for(int j=1;j<=r;j++)p=p+(at(-j)+at(j))*float(r+1-j);
                return p*(1.f/((r+1)*(r+1)));
            };
            float angle=unit(at(0)-at(-5)).dot(unit(at(5)-at(0)));
            float corner=smooth((.76f-angle)/.89f);
            P point=mix(kernel(11),kernel(2),corner);
            P shift=point-initial[i];
            float limit=mix(1.84f,.65f,corner);
            next[i]=initial[i]+shift*min(1.f,limit/max(.001f,shift.len()));
        }
        q.swap(next);
    }
    return q;
}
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
            nodes.push_back(at(i));int j=min(i+14,n);
            for(;j>i+2;j--){
                P u=unit(at(j)-at(i));float deviation=0;
                for(int k=i+1;k<j;k++){P v=at(k)-at(i);deviation=max(deviation,abs(v.x*u.y-v.y*u.x));}
                if(deviation<.32f)break;
            }
            i=j;
        }
        int m=int(nodes.size());knots+=m;
        svg<<"M";pt(nodes[0]);
        for(int i=0;i<m;i++){
            P a=nodes[(i+m-1)%m],b=nodes[i],c=nodes[(i+1)%m],d=nodes[(i+2)%m];
            float length=(c-b).len();
            P k=b+unit(unit(b-a)+unit(c-b))*(length*.33f);
            P l=c-unit(unit(c-b)+unit(d-c))*(length*.33f);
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

void applyCurves(const Map& coverage,const Image& orig,const Image& base,Sep& lines, Image& result){
    const int w=base.w,h=base.h;
    // Transfer local ink color from the old plate. Never multiply an opaque
    // monochrome line across a highlight; retain the original line pigment.
    auto tensor=field(orig);
    auto alpha=lines.alpha;auto pigment=lines.ink;
    #pragma omp parallel for
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        float v=alpha(x,y);
        float m=0;
        for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++)
            m+=coverage.edge(x+i,y+j)*(i? .2f:.6f)*(j?.2f:.6f);
        m=clip(m);
        result(x,y)=base(x,y);
        if(m==0&&v<.005f)continue;
        float peak=v,total=.00001f;RGB sum{};
        for(int j=-4;j<=4;j+=2)for(int i=-4;i<=4;i+=2){
            float r=float(i*i+j*j),a=alpha.edge(x+i,y+j);
            float weight=sq(a)/(1+.22f*r);
            sum=sum+pigment.edge(x+i,y+j)*weight;total+=weight;
            peak=max(peak,a/(1+.012f*r));
        }
        RGB p=base(x,y);
        RGB tint=sum*(1/total);
        RGB follow=bound(p-gray(34));
        RGB color=mix(follow,tint,smooth((total-.04f)/.49f));
        color=mix(color,pigment(x,y),smooth(v/.48f)*.72f);
        // Reduce displaced margins but keep shadow and fill information.
        float local=smooth((peak-.09f)/.52f);
        float cover=m*max(.40f,peak);
        float target=mix(v,cover,(m>v?.72f:.49f)*(.64f+.36f*local));
        if(m>0&&v<.1f)target=max(target,.59f*cover);
        RGB before=orig(x,y);
        color=mix(color,pigment(x,y),smooth(v/.14f)*(1-smooth(m/.47f)));
        // Clamp the difference in image space at high contrast discontinuities.
        RGB after=mix(p,color,target);
        float change=sqrtf((after-before).norm());
        auto n=normal(tensor,x,y);
        float vivid=clip((max({p.r,p.g,p.b})-min({p.r,p.g,p.b})-32)/68);
        float trust=.42f+.58f*smooth((n.q-.18f)/.62f);
        float amt=trust*(1-.35f*vivid)*min(1.f,(11+18*local)/max(.01f,change));
        float finalA=mix(v,target,amt);
        RGB finalC=(pigment(x,y)*(v*(1-amt))+color*(target*amt))*(1/max(.001f,finalA));
        auto round8=[](RGB c){return RGB{float(byteValue(c.r)),float(byteValue(c.g)),float(byteValue(c.b))};};
        lines.alpha(x,y)=byteValue(finalA*255)/255.f;lines.ink(x,y)=round8(finalC);
        result(x,y)=round8(mix(p,lines.ink(x,y),lines.alpha(x,y)));
    }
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
    if(argc!=3&&argc!=4){puts("Polish.exe original_layers new_directory [reference]");return 1;}
    fs::path dir=argv[2],src=argv[1];
    if(fs::exists(dir)&&!fs::is_empty(dir))throw runtime_error("Choose new directory");
    fs::create_directories(dir);
    auto art=readImage(src/"lineart.png"),original=readImage(src/"merged.png");
    int w=art.w,h=art.h;
    if(w!=original.w||h!=original.h||w%2||h%2)throw runtime_error("Incompatible layer dimensions");
    auto t=field(original);
    auto density=prep(art,original,t);
    join(density,paths(density,.412f),original);
    auto loops=paths(density,.412f);
    Pen pen(w,h,dir/"curves.svg");
    for(auto& p:loops)pen.draw(fair(inset(regular(p),density)));
    auto coverage=pen.render();
    Image view(w,h);
    for(size_t i=0;i<coverage.v.size();i++)view.v[i]=mix(gray(255),RGB{28,24,32},coverage.v[i]);
    writeImage(reduce(view,4),dir/"preview.png");
    compare(art,view,dir/"details.png");
    auto ink=readInk(src/"ink.png");
    Image base=readImage(src/"color.png"),result(w,h);
    if(ink.ink.w!=w||ink.ink.h!=h||base.w!=w||base.h!=h)throw runtime_error("Mismatched plate dimensions");
    applyCurves(coverage,original,base,ink,result);
    compare(original,result,dir/"tones.png");
    auto reference=argc==4?fs::path(argv[3]):src/"../../Daniya/original.jpg";
    if(fs::exists(reference)){
        auto ref=readImage(reference);report(original,ref);report(result,ref);
    }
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
