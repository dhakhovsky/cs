// Premultiplied sprites. All distances are in physical screen pixels.
struct Sprite { float4 box; float4 tint; float4 param; };
cbuffer Scene : register(b0) { float4 frame; Sprite sprites[1024]; };
Texture2D atlas : register(t0);
SamplerState linearClamp : register(s0);
struct Vertex {
    float4 pos : SV_POSITION;
    float2 uv : TEXCOORD0;
    nointerpolation float4 tint : COLOR0;
    nointerpolation float4 param : TEXCOORD1;
    nointerpolation float2 size : TEXCOORD2;
};
float hash(float n) { return frac(sin(n)*43758.5453); }
Vertex VSMain(uint id : SV_VertexID, uint instance : SV_InstanceID) {
    Vertex o;
    float2 uv=float2(id&1,id>>1);
    Sprite s=sprites[instance];
    float2 center=s.box.xy, size=s.box.zw;
    float angle=s.param.y;
    if(s.param.x==4) {
        // 1536 independent streaks from one center. No CPU particle updates.
        float seed=instance+frame.w;
        float t=saturate(frame.z/(.89+.11*hash(seed+9)));
        angle=6.2831853*hash(seed);
        float d=lerp(.32,1.,hash(seed+4))*s.box.z;
        float r=d*smoothstep(0.,1.,t);
        float speed=d*6*t*(1-t);
        center+=r*float2(cos(angle),sin(angle))+float2(0,frame.y*.14*t*t);
        float twinkle=pow(saturate(sin(angle+frame.z*(30+29*hash(seed+2)))),5.);
        float depth=hash(seed+6);
        size=float2(17+speed*.054,10+depth*13+twinkle*18)*s.box.w;
        s.tint.a*=smoothstep(0.,.13,t)*(1-smoothstep(.32,1.,t))*(.15+.45*depth+.4*twinkle);
        s.param.z=twinkle;
    }
    float2 p=(uv-.5)*size;
    p=float2(p.x*cos(angle)-p.y*sin(angle),p.x*sin(angle)+p.y*cos(angle));
    o.pos=float4((center+p)/frame.xy*float2(2,-2)+float2(-1,1),0,1);
    o.uv=uv; o.size=size; o.tint=s.tint; o.param=s.param;
    return o;
}
float4 PSMain(Vertex i) : SV_TARGET {
    float kind=i.param.x;
    float2 p=(i.uv-.5)*i.size;
    float2 q=i.uv*2-1;
    float a=1;
    if(kind==0) {
        float radius=i.param.z;
        p.x=max(0,abs(p.x)-i.param.w);
        float d=length(p)-radius;
        a=saturate(.5-d)+.18*exp2(-abs(d)*.75)*saturate(d);
    } else if(kind==1) {
        float r=length(q);
        a=exp2(-5*r*r)*(1-smoothstep(.72,1.,r));
    } else if(kind==8) {
        float k=i.param.z;
        float2 cell=float2(fmod(k,16.),floor(k/16.));
        float2 stepUV=.23/i.size;
        float coverage=0;
        [unroll] for(int j=0;j<4;j++) {
            float2 offset=float2(j%2,j/2)*2-1;
            float2 tc=clamp(i.uv+offset*stepUV,.01,.99);
            coverage+=atlas.SampleLevel(linearClamp,(cell+tc)/16.,0).r;
        }
        a=.0625*coverage+.035*exp2(-3*dot(q,q));
    } else if(kind==2) {
        float k=i.param.z;
        float2 uv=(float2(fmod(k,16.),floor(k/16.))+i.uv)/16.;
        // Each cell contains a 96 px grayscale glyph. Integrate the screen
        // pixel footprint so thin strokes survive strong minification.
        float2 stepUV=1.0/(16.0*i.size);
        float2 lo=(float2(fmod(k,16.),floor(k/16.))+.01)/16.;
        float2 hi=lo+.98/16.;
        float coverage=0;
        [unroll] for(int y=0;y<4;y++) {
            [unroll] for(int x=0;x<4;x++) {
                float2 p0=uv+((float2(x,y)-1.5)*.25)*stepUV;
                coverage+=atlas.SampleLevel(linearClamp,clamp(p0,lo,hi),0).r;
            }
        }
        coverage=saturate(coverage/16.);
        float ink=smoothstep(.015,.97,coverage);
        float shade=0;
        [unroll] for(int j=-1;j<=1;j++) {
            [unroll] for(int h=-1;h<=1;h++) {
                float2 p1=uv+(float2(h,j)*1.05-float2(0,.65))*stepUV;
                shade+=atlas.SampleLevel(linearClamp,clamp(p1,lo,hi),0).r;
            }
        }
        float halo=saturate(shade*.16)*(1-ink);
        return float4(i.tint.rgb*ink+float3(.012,.024,.04)*halo,ink+halo)*i.tint.a;
    } else if(kind==3) {
        float r=length(q);
        a=(exp2(-4*r*r)+.34*exp2(-120*pow(abs(r-i.param.z),2.)))*(1-smoothstep(.85,1.,r));
    } else if(kind==6) {
        q*=1.3;
        float radial=length(q);
        a=1-smoothstep(.36,1.28,radial);
        float2 direction=i.param.zw;
        if(dot(direction,direction)>.5) {
            float facing=dot(q,direction)/max(.001,radial);
            float hot=radial-.88;
            float glow=.65*smoothstep(.28,.88,radial)+.35*exp2(-180*hot*hot);
            a=glow*smoothstep(.42,1.,facing)*(1-smoothstep(.84,1.28,radial));
        }
    } else if(kind==7) {
        // Local x follows the projected arrow. Leave space beyond both ends for bloom.
        float span=max(.01,i.param.z);
        float radius=max(.01,i.param.w);
        float t=p.x/span+.5;
        float u=saturate(t);
        float y=p.y/radius;
        float endDist=(t-u)*span/radius;
        float taper=.16+.84*(1-u);
        float mist=exp2(-2.6*y*y/(taper+.2)-3*endDist*endDist);
        float vein=exp2(-abs(p.y)*1.55-15*endDist*endDist);
        float ribbon=abs(y)-.52*sin(3.14159*u)*(1-.55*u);
        float silk=exp2(-48*ribbon*ribbon)*sin(3.14159*u);
        float nose=(t-1)*span/radius;
        float spark=exp2(-13*(nose*nose+y*y));
        float core=saturate(vein*(.48+.52*u)+.7*spark);
        float opacity=saturate(.36*mist+.44*silk+core)*i.tint.a;
        return float4(lerp(i.tint.rgb,float3(.91,.98,1.),core*.84)*opacity,opacity);
    } else if(kind==5) {
        float t=i.param.w>0 ? i.uv.y : 1-i.uv.y;
        float edge=abs(p.x-t*i.param.z)-(1-t)*abs(i.param.w);
        a=saturate(.5-edge/max(.001,fwidth(edge)));
    } else if(kind==4) {
        float core=exp2(-32*q.y*q.y-3*q.x*q.x);
        float star=exp2(-.35*p.x*p.x-5*q.y*q.y);
        a=.64*core+.31*exp2(-4*dot(q,q))+i.param.z*star;
    }
    float alpha=saturate(a)*i.tint.a;
    return float4(i.tint.rgb*alpha,alpha);
}
