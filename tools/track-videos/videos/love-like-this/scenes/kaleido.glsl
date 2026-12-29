vec2 q=cam(p);float r=length(q),a=atan(q.y,q.x)+uT*.06;float n=uP.x;float sg=2.*PI/n;a=mod(a,sg);a=abs(a-sg*.5);vec2 z=vec2(cos(a),sin(a))*r;
z=R(uT*.05)*z;z*=uP.y*(1.-.05*uK);z+=.02*vec2(sin(z.y*9.+uT*2.),cos(z.x*9.-uT*1.6))*(.4+uM);vec2 uv=(uP.w>1.5?vec2(.74,.38):vec2(.5,.45))+z*.42+.20*vec2(sin(uT*.13+uP.z),cos(uT*.10+uP.z*1.7));
uv=abs(mod(uv+1.,2.)-1.);uv=mix(vec2(.085),vec2(.915),uv);col=texture(tCov,uv).rgb;
float ring=abs(r-(fract(uB*.5)*2.3));
col=mix(col,INK,fill(r-.13-.03*uK));col=mix(col,PAPER,fill(r-.115-.03*uK));col=mix(col,C[2],fill(r-.07-.03*uK));
