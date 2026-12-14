#include "llama.h"
#include "ggml-backend.h"
#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <map>
#include <cstring>
#include <stdexcept>
#include <filesystem>
#include <algorithm>
void req(bool b,const char*m){if(!b)throw std::runtime_error(m);}
struct Capture{std::map<std::string,std::vector<float>> data;std::map<std::string,std::vector<int32_t>> ints;std::map<std::string,std::vector<int64_t>> shapes;};
bool callback(ggml_tensor*t,bool ask,void*opaque){
 auto& c=*static_cast<Capture*>(opaque);std::string n=t->name;
 bool want=n=="attn_gated-27"||n=="ffn_inp-27"||n=="ffn_norm-27"||n=="ffn_moe_topk-27"||n=="ffn_out-27"||n=="result_norm";
 if(ask)return want;
 if(!want)return true;
 req(t->type==GGML_TYPE_F32||t->type==GGML_TYPE_I32,"TYPE");
 std::vector<unsigned char>raw(ggml_nbytes(t));ggml_backend_tensor_get(t,raw.data(),0,raw.size());
 c.shapes[n]={t->ne[0],t->ne[1],t->ne[2],t->ne[3]};auto&f=c.data[n];auto&ii=c.ints[n];f.clear();ii.clear();
 for(int64_t l=0;l<t->ne[3];l++)for(int64_t k=0;k<t->ne[2];k++)for(int64_t j=0;j<t->ne[1];j++)for(int64_t i=0;i<t->ne[0];i++){
 size_t off=l*t->nb[3]+k*t->nb[2]+j*t->nb[1]+i*t->nb[0];req(off+4<=raw.size(),"STRIDE");if(t->type==GGML_TYPE_F32){float v;std::memcpy(&v,raw.data()+off,4);f.push_back(v);}else{int32_t v;std::memcpy(&v,raw.data()+off,4);ii.push_back(v);}
 }return true;
}
template<class T>void save(const std::string&p,const std::vector<T>&v){std::ofstream f(p,std::ios::binary);f.write(reinterpret_cast<const char*>(v.data()),v.size()*sizeof(T));req(bool(f),"WRITE");}

#include <iterator>
#include <cmath>
#include <iomanip>
std::string txt(const std::string&p){std::ifstream f(p,std::ios::binary);req(bool(f),"FILE");return {std::istreambuf_iterator<char>(f),{}};}
std::vector<llama_token> tok(const llama_vocab*v,const std::string&s){std::vector<llama_token>t(2048);int n=llama_tokenize(v,s.data(),s.size(),t.data(),t.size(),false,true);req(n>0&&n<=1024,"TOKEN");t.resize(n);return t;}
struct Row{std::string id;size_t prompt;std::vector<llama_token>t;};
std::vector<Row> load(const llama_vocab*v,const std::string&p){std::ifstream f(p);req(bool(f),"MANIFEST_OPEN");std::vector<Row>r;std::string id,a,b;while(std::getline(f,id)){req(bool(std::getline(f,a))&&bool(std::getline(f,b)),"MANIFEST");req(id.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-")==std::string::npos,"ID");auto t=tok(v,txt(a)),u=tok(v,txt(b));req(u.size()>t.size()&&std::equal(t.begin(),t.end(),u.begin())&&llama_vocab_is_eog(v,u.back()),"PREFIX");r.push_back({id,t.size(),u});}req(!r.empty(),"COUNT");return r;}
int main(int argc,char**argv){try{req(argc==5||argc==6,"ARGS model manifest output adapter-or-dash [scale]");std::filesystem::create_directories(argv[3]);
 llama_backend_init();ggml_backend_load_all();auto dev=ggml_backend_dev_by_name("CUDA0");req(dev,"CUDA");ggml_backend_dev_t devices[]={dev,nullptr};llama_model_tensor_buft_override over[]={{"^token_embd\\.weight$",ggml_backend_dev_buffer_type(dev)},{nullptr,nullptr}};
 auto mp=llama_model_default_params();mp.devices=devices;mp.tensor_buft_overrides=over;mp.n_gpu_layers=-1;mp.split_mode=LLAMA_SPLIT_MODE_NONE;mp.main_gpu=0;mp.load_mode=LLAMA_LOAD_MODE_NONE;mp.lazy_mode=LLAMA_LAZY_MODE_OFF;mp.no_host=true;
 auto*m=llama_model_load_from_file(argv[1],mp);req(m,"MODEL");auto*v=llama_model_get_vocab(m);int nv=llama_vocab_n_tokens(v);req(nv==130560,"VOCAB");
 auto cp=llama_context_default_params();cp.n_ctx=1024;cp.n_batch=1024;cp.n_ubatch=1024;cp.n_seq_max=1;cp.n_threads=4;cp.n_threads_batch=4;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.type_k=GGML_TYPE_F16;cp.type_v=GGML_TYPE_F16;

 Capture cap;cp.cb_eval=callback;cp.cb_eval_user_data=&cap;
 auto*ctx=llama_init_from_model(m,cp);req(ctx,"CTX");llama_adapter_lora*ad=nullptr;if(std::string(argv[4])!="-"){ad=llama_adapter_lora_init(m,argv[4]);req(ad,"ADAPTER");float scale=argc==6?std::stof(argv[5]):1;req(llama_set_adapters_lora(ctx,&ad,1,&scale)==0,"SET");}

 auto rows=load(v,argv[2]);std::ofstream summary(std::string(argv[3])+"/rows.tsv");int total=0;double loss=0;
 for(auto&row:rows){
  llama_memory_clear(llama_get_memory(ctx),true);std::string d=std::string(argv[3])+"/"+row.id;std::filesystem::create_directories(d);
  std::vector<float> x,z,ff,h,logits;std::vector<int32_t> top,targets,geometry;
  for(size_t start=0;start+1<row.t.size();){
   size_t count=start==0?row.prompt:std::min(size_t(2),row.t.size()-1-start);req(count>0,"COUNT");int nout=start==0?1:count;
   cap=Capture{};auto batch=llama_batch_init(count,0,1);batch.n_tokens=count;
   for(size_t j=0;j<count;j++){batch.token[j]=row.t[start+j];batch.pos[j]=start+j;batch.n_seq_id[j]=1;batch.seq_id[j][0]=0;batch.logits[j]=start+j+1>=row.prompt;}
   req(llama_decode(ctx,batch)==0,"DECODE");llama_batch_free(batch);llama_synchronize(ctx);
   auto append=[&](std::vector<float>&dst,const char*key,int width,int expected,bool tail){auto&v=cap.data.at(key);req(v.size()==size_t(width)*expected,"CAPTURE_SHAPE");dst.insert(dst.end(),tail?v.end()-width*nout:v.begin(),v.end());};
   append(x,"attn_gated-27",4096,count,true);append(z,"ffn_inp-27",2048,nout,false);append(ff,"ffn_out-27",2048,nout,false);append(h,"result_norm",2048,nout,false);
   auto&rt=cap.ints.at("ffn_moe_topk-27");req(rt.size()==size_t(nout)*16,"ROUTE_SHAPE");top.insert(top.end(),rt.begin(),rt.end());
   for(int j=int(count)-nout;j<int(count);j++){auto*l=llama_get_logits_ith(ctx,j);req(l,"LOGITS");logits.insert(logits.end(),l,l+nv);int target=row.t[start+j+1];targets.push_back(target);float max=*std::max_element(l,l+nv);double den=0;for(int k=0;k<nv;k++)den+=std::exp(double(l[k]-max));loss+=std::log(den)+max-l[target];total++;}geometry.push_back(nout);start+=count;
  }
  req(targets.size()==row.t.size()-row.prompt,"TARGET_COUNT");save(d+"/x.f32",x);save(d+"/z.f32",z);save(d+"/ff.f32",ff);save(d+"/norm.f32",h);save(d+"/logits.f32",logits);save(d+"/top.i32",top);save(d+"/target.i32",targets);save(d+"/geometry.i32",geometry);
  summary<<row.id<<"\t"<<targets.size()<<"\t"<<row.prompt<<"\n";summary.flush();std::cout<<"ROW "<<row.id<<" targets "<<targets.size()<<std::endl;
 }
 std::cout<<std::setprecision(12)<<"NATIVE_CE "<<loss/total<<" TOKENS "<<total<<std::endl;
 llama_free(ctx);llama_model_free(m);llama_backend_free();return 0;
 }catch(const std::exception&e){std::cerr<<"M176_CAPTURE "<<e.what()<<std::endl;return 1;}}
