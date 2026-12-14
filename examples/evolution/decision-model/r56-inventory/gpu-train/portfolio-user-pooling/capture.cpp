#include "llama.h"
#include "ggml-backend.h"
#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <stdexcept>
#include <cmath>
static void need(bool v,const char*m){if(!v)throw std::runtime_error(m);}
int main(int argc,char**argv){try{
 need(argc==6,"ARGS model prompts output meta bos");
 llama_backend_init();ggml_backend_load_all();auto dev=ggml_backend_dev_by_name("CUDA0");need(dev,"GPU");
 ggml_backend_dev_t devices[]={dev,nullptr};llama_model_tensor_buft_override overrides[]={{"^token_embd\\.weight$",ggml_backend_dev_buffer_type(dev)},{nullptr,nullptr}};
 auto mp=llama_model_default_params();mp.devices=devices;mp.tensor_buft_overrides=overrides;mp.n_gpu_layers=-1;mp.split_mode=LLAMA_SPLIT_MODE_NONE;mp.main_gpu=0;mp.load_mode=LLAMA_LOAD_MODE_NONE;mp.lazy_mode=LLAMA_LAZY_MODE_OFF;mp.no_host=true;
 auto *m=llama_model_load_from_file(argv[1],mp);need(m,"MODEL");
 auto cp=llama_context_default_params();cp.n_ctx=4096;cp.n_batch=256;cp.n_ubatch=256;cp.n_seq_max=1;cp.n_threads=4;cp.n_threads_batch=4;cp.embeddings=true;cp.pooling_type=LLAMA_POOLING_TYPE_NONE;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.type_k=GGML_TYPE_F16;cp.type_v=GGML_TYPE_F16;
 auto *c=llama_init_from_model(m,cp);need(c,"CONTEXT");
 auto *v=llama_model_get_vocab(m);int d=llama_model_n_embd_out(m),bos=std::stoi(argv[5]);need(d>0&&d<=8192,"DIM");
 std::ifstream in(argv[2]);std::ofstream out(argv[3],std::ios::binary),meta(argv[4]);need(bool(in)&&bool(out)&&bool(meta),"FILES");
 std::string s;int count=0;meta<<"dim\tpromptTokens\tseconds\n";
 while(std::getline(in,s)){
   need(++count<=154&&!s.empty(),"COUNT");std::vector<llama_token> t(2048);
   int n=llama_tokenize(v,s.data(),s.size(),t.data(),t.size(),true,false);need(n>0&&n<256,"TOKENS");t.resize(n);
   if(t.front()!=bos)t.insert(t.begin(),bos);
   need(t.size()<=256&&t.front()==bos,"BOS");
   llama_memory_clear(llama_get_memory(c),true);
   auto b=llama_batch_init(t.size(),0,1);b.n_tokens=t.size();
   for(size_t i=0;i<t.size();i++){b.token[i]=t[i];b.pos[i]=i;b.n_seq_id[i]=1;b.seq_id[i][0]=0;b.logits[i]=true;}
   need(llama_decode(c,b)==0,"DECODE");llama_batch_free(b);llama_synchronize(c);
   std::vector<float> mean(d,0.f),last(d,0.f);int k=0;
   for(size_t j=0;j<t.size();j++){
     if(t[j]==bos||llama_vocab_is_eog(v,t[j]))continue;
     auto *h=llama_get_embeddings_ith(c,j);need(h,"HIDDEN");
     for(int i=0;i<d;i++){need(std::isfinite(h[i]),"FINITE");mean[i]+=h[i];last[i]=h[i];}++k;
   }
   need(k>0,"USER_SPAN");for(auto &f:mean)f/=k;
   out.write(reinterpret_cast<const char*>(last.data()),d*sizeof(float));
   out.write(reinterpret_cast<const char*>(mean.data()),d*sizeof(float));
   meta<<d<<'\t'<<t.size()<<'\t'<<k<<"\n";
 }
 need(count==154&&bool(out)&&bool(meta),"FINAL_COUNT");out.close();meta.close();llama_free(c);llama_model_free(m);llama_backend_free();std::cout<<"CAPTURE_ROWS="<<count<<"\n";return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
