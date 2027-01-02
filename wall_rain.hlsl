// Static BSP triangle fan data. Projection and depth are local to the HUD.
cbuffer Mesh : register(b0) { float4 points[3072]; };
cbuffer Camera : register(b1) {
    float4 eye, forwardAxis, rightAxis, upAxis, bands0, bands1;
};
Texture2D letters : register(t0);
SamplerState linearClamp : register(s0);
struct WallVertex {
    float4 pos : SV_POSITION;
    float2 wall : TEXCOORD0;
    nointerpolation uint flags : TEXCOORD1;
    noperspective float3 bary : TEXCOORD2;
    float3 relative : TEXCOORD3;
    nointerpolation float3 faceNormal : TEXCOORD4;
};
WallVertex WallVS(uint id:SV_VertexID,uint instance:SV_InstanceID) {
    uint k=instance*3;
    float4 a=points[k], b=points[k+1], c=points[k+2];
    float3 world=id==0 ? a.xyz : (id==1 ? float3(a.w,b.xy) : float3(b.zw,c.x));
    float3 d=world-eye.xyz;
    float depth=dot(d,forwardAxis.xyz);
    WallVertex v;
    v.pos=float4(dot(d,rightAxis.xyz)*forwardAxis.w,dot(d,upAxis.xyz)*rightAxis.w,depth-1,depth);
    // Project gravity onto each face. Keep both texture axes in world units
    // so columns follow the incline without stretching across sloped masonry.
    float3 across=float3(c.yz,0)/max(length(c.yz),.0001);
    float3 normal=cross(float3(a.w,b.xy)-a.xyz,float3(b.zw,c.x)-a.xyz);
    normal/=max(length(normal),.0001);
    v.relative=d;
    v.faceNormal=normal;
    float3 down=normal*normal.z-float3(0,0,1);
    down/=max(length(down),.0001);
    v.wall=float2(dot(world,across),dot(world,down));
    v.flags=(uint)c.w;
    v.bary=id==0 ? float3(1,0,0) : (id==1 ? float3(0,1,0) : float3(0,0,1));
    return v;
}
float hash1(float x) { return frac(sin(x*19.73)*3758.56); }
float4 WallPS(WallVertex i):SV_TARGET {
    float x=i.pos.x*bands1.w;
    float edge=min(x,1-x);
    // Pixel distances to real BSP creases. Transparent surfaces still write
    // depth, so a nearer step masks the lettering on a more distant wall.
    float3 dx=ddx(i.bary), dy=ddy(i.bary);
    float3 px=abs(i.bary)*rsqrt(max(dx*dx+dy*dy,1e-12));
    float dist=min((i.flags&2u)!=0 ? px.x : 999.,
               min((i.flags&4u)!=0 ? px.y : 999.,(i.flags&8u)!=0 ? px.z : 999.));
    float d=dist*clamp(1600.*bands1.w,.45,1.6);
    float core=1-smoothstep(.35,1.6,d);
    float halo=exp2(-d*.45);
    float strength=upAxis.w*smoothstep(.00035,.0012,i.pos.w);
    float glow=(.72*core+.28*halo)*strength;
    float4 rim=float4(lerp(float3(.03,.78,.68),float3(.57,1,.93),core)*glow,glow);
    if((i.flags&1u)==0) return rim;
    int band=clamp(int(floor((edge+.03)/.06)),0,6);
    float fade=band<4 ? bands0[band%4] : bands1[band%4];
    // Always animate visible walls, tapering around the reticle.
    fade=(.65+.35*fade)*(1-.82*smoothstep(.36,.495,edge));
    // Cool grazing light follows the surface normal and the camera.
    float grazing=1-saturate(abs(dot(normalize(i.relative),i.faceNormal)));
    float light=strength*(.025+.115*grazing*grazing)*(1-smoothstep(96.,780.,length(i.relative)));
    rim+=(1-rim.a)*float4(float3(.085,.64,.72)*light,light);
    float col=floor(i.wall.x/7);
    float speed=3+hash1(col)*5;
    float2 cell=float2(i.wall.x/7,i.wall.y/9+hash1(col+23)*31-eye.w*speed);
    float tail=frac(-floor(cell.y)/22)*22;
    if(tail>10) return rim;
    float symbol=floor(36*hash1(col*17+floor(cell.y)+floor(eye.w*3)));
    float glyph=symbol<10 ? 16+symbol : 33+symbol-10;
    float2 uv=(float2(fmod(glyph,16.),floor(glyph/16.))+frac(cell))/16.;
    float ink=letters.SampleLevel(linearClamp,uv,0).r;
    float alpha=ink*.59*strength*fade*(1-tail/13)*smoothstep(1.,4.,d);
    return rim+(1-rim.a)*float4(lerp(float3(.55,1,.78),float3(.04,.65,.38),saturate(tail/4))*alpha,alpha);
}
