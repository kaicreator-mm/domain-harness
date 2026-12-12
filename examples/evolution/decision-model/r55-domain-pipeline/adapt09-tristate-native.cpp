// R5.4 CPM2 actual output-head adapter reload, exact E37 capture semantics.
// Uncompiled successor; actual model/manifest pins and lease required by separate execution pack.
#include "llama.h"
#include "ggml-backend.h"
#include "ggml.h"
#include <map>
#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <stdexcept>
#include <cstdint>
#include <cmath>
#include <algorithm>
#include <iterator>
static void req(bool v,const char *m){if(!v)throw std::runtime_error(m);}
static std::vector<llama_token> tokenize(const llama_vocab *v,const std::string &s,bool bos){
 std::vector<llama_token> t(2048);int n=llama_tokenize(v,s.data(),s.size(),t.data(),t.size(),bos,true);req(n>0&&n<=2048,"TOKENIZE");t.resize(n);return t;
}
struct Cap {
 const std::vector<std::string> names={"l_out-29"};
 std::map<std::string,std::vector<float>> val;
 size_t nt=0;
 int row=0;
};
static bool observe(ggml_tensor *t,bool ask,void *opaque){
 auto &c=*static_cast<Cap*>(opaque);std::string n=t->name;
 bool want=std::find(c.names.begin(),c.names.end(),n)!=c.names.end();
 if(ask)return want;
 if(!want)return true;
 req(t->type==GGML_TYPE_F32&&t->ne[0]==2048&&t->ne[2]==1&&t->ne[3]==1&&t->nb[0]==4,"OBS_SHAPE");
 req(t->ne[1]==int64_t(c.nt)||(n=="l_out-41"&&t->ne[1]==1),"OBS_TOKEN_AXIS");
 req(!c.val.count(n),"OBS_DUPLICATE");
 if(c.row==0)std::cerr<<"OBS_TENSOR "<<n<<" width="<<t->ne[0]<<" tokens="<<t->ne[1]<<" input_tokens="<<c.nt<<" stride="<<t->nb[1]<<"\n";
 auto &v=c.val[n];v.resize(2048);
 size_t off=(t->ne[1]-1)*t->nb[1];
 req(off+v.size()*4<=ggml_nbytes(t),"OBS_BOUNDS");
 ggml_backend_tensor_get(t,v.data(),off,v.size()*4);
 for(float x:v)req(std::isfinite(x),"OBS_FINITE");
 return true;
}
int main(int argc,char **argv){try{
 req(argc==5,"ARGS model manifest features scores");
 llama_backend_init();ggml_backend_load_all();auto dev=ggml_backend_dev_by_name("CUDA0");req(dev!=nullptr,"CUDA0");
 ggml_backend_dev_t devices[]={dev,nullptr};llama_model_tensor_buft_override overrides[]={{"^token_embd\\.weight$",ggml_backend_dev_buffer_type(dev)},{nullptr,nullptr}};
 auto mp=llama_model_default_params();mp.devices=devices;mp.tensor_buft_overrides=overrides;mp.n_gpu_layers=-1;mp.split_mode=LLAMA_SPLIT_MODE_NONE;mp.main_gpu=0;mp.load_mode=LLAMA_LOAD_MODE_NONE;mp.lazy_mode=LLAMA_LAZY_MODE_OFF;mp.no_host=true;
 auto *model=llama_model_load_from_file(argv[1],mp);req(model,"MODEL");
 auto cp=llama_context_default_params();cp.n_ctx=1024;cp.n_batch=1024;cp.n_ubatch=1024;cp.n_seq_max=1;cp.n_threads=4;cp.n_threads_batch=4;cp.embeddings=true;cp.pooling_type=LLAMA_POOLING_TYPE_NONE;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.type_k=GGML_TYPE_F16;cp.type_v=GGML_TYPE_F16;
 Cap cap;cp.cb_eval=observe;cp.cb_eval_user_data=&cap;
 auto *ctx=llama_init_from_model(model,cp);req(ctx,"CONTEXT");
 auto *v=llama_model_get_vocab(model);int d=llama_model_n_embd_out(model),nv=llama_vocab_n_tokens(v);req(d==2048&&nv==130560,"MODEL_SHAPE");
 std::ifstream in(argv[2]);std::ofstream out(argv[3],std::ios::binary),scores(argv[4]);req(bool(in)&&bool(out)&&bool(scores),"FILES");
 scores.precision(10);scores<<"row\tpromptTokens\tS\tO\tI\tU\n";
 std::string id,prompt;int count=0;const int ids[]={72,68,62,74};
 auto textfile=[](const std::string &p){std::ifstream f(p,std::ios::binary);req(bool(f),"TEXTFILE");return std::string(std::istreambuf_iterator<char>(f),{});};
 while(std::getline(in,id)){
  req(bool(std::getline(in,prompt)),"MANIFEST");auto text=textfile(prompt);auto t=tokenize(v,text,false);
  req(count<216&&t.size()>0&&t.size()+2<=1024&&t.front()==0&&std::count(t.begin(),t.end(),0)==1,"SEQUENCE_BUDGET");
  for(int k=0;k<4;k++){auto f=tokenize(v,text+std::string(1,"SOIU"[k])+"<|im_end|>",false);req(f.size()==t.size()+2&&std::equal(t.begin(),t.end(),f.begin())&&f[t.size()]==ids[k]&&llama_vocab_is_eog(v,f.back()),"ALL_LABEL_BOUNDARY");}
  cap.nt=t.size();cap.row=count;cap.val.clear();llama_memory_clear(llama_get_memory(ctx),true);
  auto batch=llama_batch_init(t.size(),0,1);batch.n_tokens=t.size();
  for(size_t i=0;i<t.size();i++){batch.token[i]=t[i];batch.pos[i]=i;batch.n_seq_id[i]=1;batch.seq_id[i][0]=0;batch.logits[i]=(i+1==t.size());}
  req(llama_decode(ctx,batch)==0,"DECODE");llama_batch_free(batch);llama_synchronize(ctx);
  auto *hv=llama_get_embeddings_ith(ctx,t.size()-1);auto *z=llama_get_logits_ith(ctx,t.size()-1);req(hv&&z&&cap.val.size()==1,"OUTPUTS");
  for(int i=0;i<d;i++)req(std::isfinite(hv[i]),"FINITE_H");
  auto &a=cap.val.at("l_out-29");out.write(reinterpret_cast<const char*>(a.data()),d*4);out.write(reinterpret_cast<const char*>(hv),d*4);
  scores<<id<<'\t'<<t.size();for(int k:ids){req(std::isfinite(z[k]),"FINITE_Z");scores<<'\t'<<z[k];}scores<<'\n';++count;
 }req(count==216&&bool(out)&&bool(scores),"COUNT");out.close();scores.close();llama_free(ctx);llama_model_free(model);llama_backend_free();std::cout<<"SCORE_ROWS="<<count<<"\n";return 0;
 }catch(const std::exception &e){std::cerr<<"R54_CPM2_CAPTURE_ERROR "<<e.what()<<"\n";return 1;}}
