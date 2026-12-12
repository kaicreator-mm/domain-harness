// M165 technical head-only LoRA probe. Actual pinned Q4 model, no body gradients.
#include "llama.h"
#include "ggml-backend.h"
#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <stdexcept>
#include <cstdint>
#include <cmath>
static void req(bool v,const char *m){if(!v)throw std::runtime_error(m);}
static std::vector<llama_token> tokenize(const llama_vocab *v,const std::string &s,bool bos){
 std::vector<llama_token> t(2048);int n=llama_tokenize(v,s.data(),s.size(),t.data(),t.size(),bos,false);req(n>0&&n<=2048,"TOKENIZE");t.resize(n);return t;
}
int main(int argc,char **argv){try{
 req(argc==5||argc==6,"ARGS model panel capture meta [adapter]");
 llama_backend_init();ggml_backend_load_all();auto dev=ggml_backend_dev_by_name("CUDA0");req(dev!=nullptr,"CUDA0");
 ggml_backend_dev_t devices[]={dev,nullptr};llama_model_tensor_buft_override overrides[]={{"^token_embd\\.weight$",ggml_backend_dev_buffer_type(dev)},{nullptr,nullptr}};
 auto mp=llama_model_default_params();mp.devices=devices;mp.tensor_buft_overrides=overrides;mp.n_gpu_layers=-1;mp.split_mode=LLAMA_SPLIT_MODE_NONE;mp.main_gpu=0;mp.load_mode=LLAMA_LOAD_MODE_NONE;mp.lazy_mode=LLAMA_LAZY_MODE_OFF;mp.no_host=true;
 auto *model=llama_model_load_from_file(argv[1],mp);req(model,"MODEL");
 auto cp=llama_context_default_params();cp.n_ctx=512;cp.n_batch=256;cp.n_ubatch=256;cp.n_seq_max=1;cp.n_threads=4;cp.n_threads_batch=4;cp.embeddings=true;cp.pooling_type=LLAMA_POOLING_TYPE_NONE;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.type_k=GGML_TYPE_F16;cp.type_v=GGML_TYPE_F16;
 auto *ctx=llama_init_from_model(model,cp);req(ctx,"CONTEXT");
 if(argc==6){auto *a=llama_adapter_lora_init(model,argv[5]);req(a,"ADAPTER_LOAD");float scale=0;req(llama_set_adapters_lora(ctx,&a,1,&scale)==0,"ADAPTER_SET");}
 auto *v=llama_model_get_vocab(model);int d=llama_model_n_embd_out(model),nv=llama_vocab_n_tokens(v);req(d==2048&&nv==130560,"MODEL_SHAPE");
 std::ifstream in(argv[2]);std::ofstream out(argv[3],std::ios::binary),meta(argv[4]);req(bool(in)&&bool(out)&&bool(meta),"FILES");
 meta<<"dim\tvocab\ttarget\tpromptTokens\n";
 std::string line;int count=0;
 while(std::getline(in,line)){auto tab=line.find('\t');req(tab!=std::string::npos,"TSV");auto prompt=line.substr(0,tab),target=line.substr(tab+1);
 auto t=tokenize(v,prompt,true),y=tokenize(v,target,false);req(t.size()<=256&&y.size()==1,"BOUNDED_TOKEN_SHAPE");
 llama_memory_clear(llama_get_memory(ctx),true);auto batch=llama_batch_init(t.size(),0,1);batch.n_tokens=t.size();
 for(size_t i=0;i<t.size();i++){batch.token[i]=t[i];batch.pos[i]=i;batch.n_seq_id[i]=1;batch.seq_id[i][0]=0;batch.logits[i]=(i+1==t.size());}
 req(llama_decode(ctx,batch)==0,"DECODE");llama_batch_free(batch);llama_synchronize(ctx);
 auto *h=llama_get_embeddings_ith(ctx,-1);auto *z=llama_get_logits_ith(ctx,-1);req(h&&z,"HIDDEN_AND_LOGITS");
 for(int i=0;i<d;i++)req(std::isfinite(h[i]),"FINITE_H");for(int i=0;i<nv;i++)req(std::isfinite(z[i]),"FINITE_Z");
 out.write(reinterpret_cast<const char*>(h),d*sizeof(float));out.write(reinterpret_cast<const char*>(z),nv*sizeof(float));meta<<d<<'\t'<<nv<<'\t'<<y[0]<<'\t'<<t.size()<<'\n';++count;
 }
 req(count==6&&bool(out)&&bool(meta),"COUNT");out.close();meta.close();llama_free(ctx);llama_model_free(model);llama_backend_free();std::cout<<"CAPTURE_ROWS="<<count<<"\n";return 0;
 }catch(const std::exception &e){std::cerr<<"M165_ERROR "<<e.what()<<"\n";return 1;}}
