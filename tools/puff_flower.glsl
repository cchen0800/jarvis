// Puff flower: the "Eternal Bloom" reel, recreated (Chris, 2026-10-29: "no
// recreate it, i want to do this for other type of abstract animations").
// Each frame of his recording was fitted with the same shapes as here, until
// the two pictures matched: 12 puffy petals (ellipsoids, the outer end
// narrowed like an egg) that flip about their middles, a flat core under them, and a stem (12 tubes along a curve). Each ray meets each shape in closed form.
// The colour runs through a loop of 10 colours, plus a place that slides over
// time: on the petals it is the angle between the surface and the camera's
// line tilted up by u_K (turned by u_R in the spin, so the colours turn
// with the head), so the bands wrap over each puffy petal; on the
// core it steps out in rings from the middle of its outline; on the tubes
// it is the angle between the surface and the camera. The
// page script (tools/puff_flower.js) turns each moment into the
// shapes: u_E ellipsoids (3 rows of the ray transform with the centre, then
// colour place, span, along, how much the end along narrows), u_C tubes (end, radius; end, colour place;
// span, along, start, length), u_P the colour loop (linear light, place),
// u_G (focal length, falloff power, ease, edge softness), u_B rough spheres
// round the head and the stem. Where two shapes overlap, the front one melts
// into the one behind over SOFT pixels in from its edge (on a picture 1842
// tall); against the ground its edge stays sharp.
#define NE 13
#define SOFT 24.0
#define NC 12
uniform vec4 u_E[52];
uniform vec4 u_C[36];
uniform vec4 u_P[10];
uniform vec4 u_G;
uniform vec4 u_B[2];
uniform float u_K;
uniform mat3 u_R;
const vec3 GROUND=vec3(206.,215.,234.)/255.;
float d1,a1,s1,d2,a2,s2;vec3 c1,c2;
vec3 srgb(vec3 c){c=clamp(c,0.,1.);return mix(c*12.92,1.055*pow(c,vec3(1./2.4))-.055,step(.0031308,c));}
vec3 loopc(float x){x=fract(x);
vec4 a=u_P[9];a.w-=1.;vec4 b=u_P[0];
for(int j=0;j<10;j++){vec4 p=u_P[j];if(p.w<=x){a=p;b=j<9?u_P[j+1]:vec4(u_P[0].xyz,1.);}}
float w=clamp((x-a.w)/max(b.w-a.w,1e-5),0.,1.);w+=u_G.z*(w*w*(3.-2.*w)-w);
return srgb(mix(a.xyz,b.xyz,w));}
float melt(float a,float e,float w){return SOFT>0.?a*(.01+.99*smoothstep(0.,w,e)):a;}
// The two nearest shapes are kept. Any other shape is laid into the second,
// in front of it or behind it, as the fitter lays every shape: a faint
// edge in front never pushes a solid shape out and lets the ground through
// (Chris, 2026-11-03: "white gaps in between the petals").
void lay(inout float a,inout float s,inout vec3 c,float ab,float sb,vec3 cb){
c=(c*s+cb*sb*(1.-s))/max(s+sb*(1.-s),1e-6);a=1.-(1.-a)*(1.-ab);s=1.-(1.-s)*(1.-sb);}
void put(float d,float a,float s,vec3 c){
if(d<d1){lay(a1,s1,c1,a2,s2,c2);d2=d1;a2=a1;s2=s1;c2=c1;d1=d;a1=a;s1=s;c1=c;}
else if(d<d2){lay(a,s,c,a2,s2,c2);d2=d;a2=a;s2=s;c2=c;}else lay(a2,s2,c2,a,s,c);}
float ring(float c){return pow(max(acos(clamp(c,0.,.9999))/1.5707963,1e-6),u_G.y);}
float fall(vec3 n,vec3 rd){return ring(dot(n,-rd));}
float ang(float c){return pow(max(acos(clamp(c,-.9999,.9999))/1.5707963,1e-6),u_G.y);}
bool near(vec4 b,vec3 rd){float t=dot(b.xyz,rd);return length(b.xyz-rd*t)<b.w;}
void main(){
float AS=r.x/r.y;vec2 uv=(v-.5)*vec2(AS,1.);
vec3 rd=normalize(vec3(uv,-u_G.x));
float px=u_G.x*r.y,tau=u_G.w*r.y/1842.,mw=max(SOFT,1e-3)*r.y/1842.;
d1=1e9;a1=0.;s1=0.;d2=1e9;a2=0.;s2=0.;c1=vec3(0.);c2=vec3(0.);
if(near(u_B[0],rd))for(int i=0;i<NE;i++){
vec4 r0=u_E[4*i],r1=u_E[4*i+1],r2=u_E[4*i+2],m=u_E[4*i+3];
vec3 o=-vec3(r0.w,r1.w,r2.w);
vec3 ol=vec3(dot(r0.xyz,o),dot(r1.xyz,o),dot(r2.xyz,o)),dl=vec3(dot(r0.xyz,rd),dot(r1.xyz,rd),dot(r2.xyz,rd));
float a=dot(dl,dl),b=dot(dl,ol),ts=-b/a;
vec3 q=ol+ts*dl;float lq=clamp(q.x,0.,1.),sw=1.-m.w*lq*lq,h=sqrt(q.x*q.x+dot(q.yz,q.yz)/(sw*sw)+1e-9);
vec3 qn=q/h;float sc=length(qn/vec3(length(r0.xyz),length(r1.xyz),length(r2.xyz)));
float t=ts;vec3 pl=qn;
if(h<1.){float hf=sqrt(max(1.-h*h,1e-10))*inversesqrt(a);t=ts-hf;pl=q-hf*dl;}
float dep=t*(-rd.z),e=(1.-h)*sc*px/max(dep,1e-3),al=1./(1.+exp(-e/tau));
if(al<.002||dep>=d2&&s1+s2-s1*s2>.998)continue;
vec3 nw=normalize(pl.x*r0.xyz+pl.y*r1.xyz+pl.z*r2.xyz),lv=u_R*normalize(-rd*cos(u_K)+vec3(0.,sin(u_K),0.));
float rg=i<NE-1?ang(dot(nw,lv)):ring(-dot(pl,dl)*inversesqrt(a));
put(dep,al,melt(al,e,mw),loopc(m.x+m.y*rg+m.z*pl.x));}
for(int i=0;i<NC;i++){
if(!near(u_B[1],rd))continue;
vec4 A=u_C[3*i],Bv=u_C[3*i+1],M=u_C[3*i+2];
vec3 pa=A.xyz,pb=Bv.xyz,ba=pb-pa,oa=-pa;float ra=A.w;
float baba=dot(ba,ba),bard=dot(ba,rd),baoa=dot(ba,oa),rdoa=dot(rd,oa),oaoa=dot(oa,oa);
float qa=baba-bard*bard,qb=baba*rdoa-baoa*bard,qc=baba*oaoa-baoa*baoa-ra*ra*baba,hh=qb*qb-qa*qc;
float u=clamp((baoa-rdoa*bard)/max(baba-bard*bard,1e-9),0.,1.),ts=u*bard-rdoa;
float hd=length(ts*rd-(pa+u*ba));
float t=ts;bool hit=false;
if(hh>0.){float tb=(-qb-sqrt(hh))/max(qa,1e-9),y=baoa+tb*bard;
if(y>0.&&y<baba){t=tb;hit=true;}
else{vec3 oc=y<=0.?oa:-pb;float b2=dot(rd,oc),h2=b2*b2-dot(oc,oc)+ra*ra;if(h2>0.){t=-b2-sqrt(h2);hit=true;}}}
float dep=t*(-rd.z),e=(ra-hd)*px/max(dep,1e-3),al=1./(1.+exp(-e/tau));
if(al<.002||dep>=d2&&s1+s2-s1*s2>.998)continue;
vec3 p=t*rd;float uh=clamp(dot(p-pa,ba)/baba,0.,1.);
vec3 n=normalize(p-(pa+uh*ba));
put(dep,al,melt(al,e,mw),loopc(Bv.w+M.x*fall(n,rd)+M.y*(M.z+(hit?uh:u)*M.w)));}
float w1=s1,w2=s2*(1.-s1),cov=1.-(1.-a1)*(1.-a2);
vec3 col=(c1*w1+c2*w2)/max(w1+w2,1e-6)*cov+GROUND*(1.-cov);
gl_FragColor=vec4(col,1.);}
