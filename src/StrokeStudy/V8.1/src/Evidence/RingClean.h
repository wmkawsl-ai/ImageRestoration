#pragma once
// Daniya V8.1. The mask limits this experiment to the upper silver link.
// Coordinates are relative to Final/focus.png. Keep other objects untouched.
bool onUpperLink(int x,int y){
    return sq((x-804.f)/115.f)+sq((y-750.f)/111.f) <= 1.f;
}

// A pinhole must be an isolated dark outlier in BOTH colour layers. Require
// most neighbours to agree, and reject continuous shadows and fine dark ridges.
bool paperHole(const Image& paper,int x,int y,RGB& estimate){
    RGB c=paper(x,y),p[8];int n=0;
    for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++)
        if(i||j)p[n++]=paper(x+i,y+j);
    sort(p,p+8,[](RGB a,RGB b){return a.luma()<b.luma();});
    float lo=p[1].luma(),hi=p[6].luma();
    estimate=(p[2]+p[3]+p[4]+p[5])*.25f;
    float d=estimate.luma()-c.luma();
    return d>=5 && lo-c.luma()>2 && hi-lo<max(9.f,1.25f*d)
        && d>=.65f*(hi-lo) && (estimate-c).norm()<sq(1.6f*d);
}

void polishRingSurface(const Image& base,Sep& layer){
    const auto published=readImage("Final/focus.png");
    if(published.w!=W||published.h!=H)throw runtime_error("Need original V8 focus.png");
    const auto paper=[](const char* path){
        auto img=readImage(path);
        if(img.w!=3544||img.h!=7680)throw runtime_error("Unexpected colour layer dimensions");
        return crop7(img,X,Y,W,H);
    };
    auto first=paper("../Daniya/color.png"),lit=paper("../Illumination/Daniya/color.png");
    auto brush=readInk("../Polish/Pressure/Daniya/ink.png");
    if(brush.ink.w!=3544||brush.ink.h!=7680)throw runtime_error("Unexpected ink dimensions");
    int count=0;
    for(int y=639;y<=861;++y)for(int x=689;x<=919;++x){
        if(!onUpperLink(x,y)||layer.alpha(x,y)>0||(published(x,y)-base(x,y)).norm()>0)continue;
        int i=X+x,j=Y+y;
        float a=brush.alpha(i,j);
        if(a<.015f || a>.78f)continue;
        float lo=a,hi=a;
        for(int u=-1;u<=1;u++)for(int v=-1;v<=1;v++){
            float t=brush.alpha(i+u,j+v);
            lo=min(lo,t);hi=max(hi,t);
        }
        // Look for a crossing of the edge of the transparent line art.
        if(hi-lo<.12f||hi<=a||lo>=a)continue;
        RGB early,rebuilt;
        if(!paperHole(first,x,y,early)||!paperHole(lit,x,y,rebuilt))continue;
        // Reapply the exact V3 ink, not a filtered copy of the merged image.
        auto c=mix(rebuilt,brush.ink(i,j),a);
        if(c.luma()-base(x,y).luma()<3.f)continue;
        // Encode the sparse corrected pixel in the V6 -> V8.1 overlay.
        layer.alpha(x,y)=1;
        layer.ink(x,y)=c;
        count++;
    }
    printf("Upper-link underpainting outliers repaired: %d\n",count);
}

void checkAndPreview(const Image& now,const Image& old,const fs::path& dir){
    auto published=readImage("Final/merged.png");
    if(published.w!=3544||published.h!=7680)throw runtime_error("Need published V8");
    int removed=0,spots=0;
    Sep correction{Image(3544,7680),Map(3544,7680)};
    for(int y=0;y<H;++y)for(int x=0;x<W;++x){
        auto c=now(x,y),a=published(X+x,Y+y),d=c-a;
        if(d.norm()==0)continue;
        if(!onUpperLink(x,y))throw runtime_error("Outside the requested link");
        if((a-old(x,y)).norm()>0){
            if((c-old(x,y)).norm()!=0||x<845||x>872||y<755||y>826)
                throw runtime_error("A different V8 stroke was modified");
            removed++;
        }else{
            if(d.luma()<2)throw runtime_error("Unexpected change outside a dark speck");
            published(X+x,Y+y)=c;
            spots++;
        }
        correction.ink(X+x,Y+y)=c;correction.alpha(X+x,Y+y)=1;
    }
    if(removed!=266||!spots)throw runtime_error("Unexpected V8 repair footprint");
    printf("Compared to published V8: %d glint pixels restored, %d dark specks repaired\n",removed,spots);
    saveInk(correction,dir/"patch-on-V8.png");
    writeImage(published,dir/"noise-only.png");
    writeImage(crop7(now,674,622,274,265),dir/"ring.png");
}
