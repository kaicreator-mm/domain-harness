// R5.5 ADAPT04 bounded Gemma final-FFN capture; source derived from exact R5.4 native capture.
// Actual compile only; separate frozen input, identity, resource, token parity and fit gates required.
#include "llama.h"
#include "ggml-backend.h"
#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <stdexcept>
#include <cstdint>
#include <cmath>
#include <algorithm>
#include <iterator>
#include <map>
#include <cstring>
struct Cap {std::map<std::string,std::vector<float>> vals;std::map<std::string,int64_t> widths;};
static bool capture(ggml_tensor*t,bool ask,void*opaque){auto&c=*static_cast<Cap*>(opaque);std::string n=t->name;bool want=n=="ffn_geglu-47"||n=="l_out-47"||n=="ffn_out-47"||n=="attn_out-47";if(ask)return want;if(!want)return true;if(t->type!=GGML_TYPE_F32||t->ne[2]!=1||t->ne[3]!=1)throw std::runtime_error("CAPTURE_SHAPE");std::vector<unsigned char> raw(ggml_nbytes(t));ggml_backend_tensor_get(t,raw.data(),0,raw.size());auto&v=c.vals[n];v.clear();c.widths[n]=t->ne[0];for(int64_t j=0;j<t->ne[1];j++)for(int64_t i=0;i<t->ne[0];i++){size_t off=j*t->nb[1]+i*t->nb[0];if(off+4>raw.size())throw std::runtime_error("CAPTURE_STRIDE");float x;std::memcpy(&x,raw.data()+off,4);v.push_back(x);}return true;}
static void req(bool v,const char *m){if(!v)throw std::runtime_error(m);}
static std::vector<llama_token> tokenize(const llama_vocab *v,const std::string &s,bool bos){
 std::vector<llama_token> t(2048);int n=llama_tokenize(v,s.data(),s.size(),t.data(),t.size(),bos,true);req(n>0&&n<=2048,"TOKENIZE");t.resize(n);return t;
}
int main(int argc,char **argv){try{
 req(argc==9,"ARGS model manifest capture meta tokenEvidence adapter scale internalOutput");
 llama_backend_init();ggml_backend_load_all();auto dev=ggml_backend_dev_by_name("CUDA0");req(dev!=nullptr,"CUDA0");
 ggml_backend_dev_t devices[]={dev,nullptr};llama_model_tensor_buft_override overrides[]={{"^token_embd\\.weight$",ggml_backend_dev_buffer_type(dev)},{nullptr,nullptr}};
 auto mp=llama_model_default_params();mp.devices=devices;mp.tensor_buft_overrides=overrides;mp.n_gpu_layers=-1;mp.split_mode=LLAMA_SPLIT_MODE_NONE;mp.main_gpu=0;mp.load_mode=LLAMA_LOAD_MODE_NONE;mp.lazy_mode=LLAMA_LAZY_MODE_OFF;mp.no_host=true;
 auto *model=llama_model_load_from_file(argv[1],mp);req(model,"MODEL");
 auto cp=llama_context_default_params();cp.n_ctx=1024;cp.n_batch=1024;cp.n_ubatch=1024;cp.n_seq_max=1;cp.n_threads=4;cp.n_threads_batch=4;cp.embeddings=true;cp.pooling_type=LLAMA_POOLING_TYPE_NONE;cp.flash_attn_type=LLAMA_FLASH_ATTN_TYPE_DISABLED;cp.type_k=GGML_TYPE_F16;cp.type_v=GGML_TYPE_F16;
 Cap cap;cp.cb_eval=capture;cp.cb_eval_user_data=&cap;
 auto *ctx=llama_init_from_model(model,cp);req(ctx,"CONTEXT");
 if(std::string(argv[6])!="-"){auto *adapter=llama_adapter_lora_init(model,argv[6]);req(adapter,"ADAPTER_LOAD");float scale=std::stof(argv[7]);req(scale==0.f||scale==1.f,"SCALE");req(llama_set_adapters_lora(ctx,&adapter,1,&scale)==0,"ADAPTER_SET");}
 std::ofstream internal(argv[8],std::ios::binary);req(bool(internal),"INTERNAL_FILE");
 auto *v=llama_model_get_vocab(model);int d=llama_model_n_embd_out(model),nv=llama_vocab_n_tokens(v);req(d==3840&&nv==262144,"MODEL_SHAPE");
 std::ifstream in(argv[2]);std::ofstream out(argv[3],std::ios::binary),meta(argv[4]),tokens(argv[5]);req(bool(in)&&bool(out)&&bool(meta)&&bool(tokens),"FILES");
 tokens<<"row\tsequence\tindex\ttoken\teog\n";
 meta<<"row\tposition\tpromptTokens\tsequenceTokens\ttarget\tdim\tvocab\n";
 std::string id,prompt,full;int count=0,total=0;
 auto textfile=[](const std::string &p){std::ifstream f(p,std::ios::binary);req(bool(f),"TEXTFILE");return std::string(std::istreambuf_iterator<char>(f),{});};
 while(std::getline(in,id)){req(std::getline(in,prompt)&&std::getline(in,full),"MANIFEST");auto t=tokenize(v,textfile(prompt),true),all=tokenize(v,textfile(full),true);
 req(count<8&&t.size()>0&&all.size()>t.size()+1&&all.size()<=1024,"SEQUENCE_BUDGET");
 req(total+int(all.size()-t.size())<=192,"TARGET_BUDGET");
 req(std::equal(t.begin(),t.end(),all.begin()),"TOKEN_PREFIX_BOUNDARY");
 req(llama_vocab_is_eog(v,all.back()),"END_OF_TURN");
 for(size_t j=t.size();j+1<all.size();j++)req(!llama_vocab_is_eog(v,all[j]),"EARLY_ASSISTANT_EOG");
 for(size_t j=0;j<t.size();j++)tokens<<id<<'\t'<<"prompt"<<'\t'<<j<<'\t'<<t[j]<<'\t'<<llama_vocab_is_eog(v,t[j])<<'\n';
 for(size_t j=0;j<all.size();j++)tokens<<id<<'\t'<<"full"<<'\t'<<j<<'\t'<<all[j]<<'\t'<<llama_vocab_is_eog(v,all[j])<<'\n';
 cap=Cap{};llama_memory_clear(llama_get_memory(ctx),true);
 auto batch=llama_batch_init(all.size()-1,0,1);batch.n_tokens=all.size()-1;
 for(size_t i=0;i+1<all.size();i++){batch.token[i]=all[i];batch.pos[i]=i;batch.n_seq_id[i]=1;batch.seq_id[i][0]=0;batch.logits[i]=true;}
 req(llama_decode(ctx,batch)==0,"DECODE");llama_batch_free(batch);llama_synchronize(ctx);
 req(cap.widths["ffn_geglu-47"]==15360&&cap.widths["l_out-47"]==3840&&cap.widths["ffn_out-47"]==3840&&cap.widths["attn_out-47"]==3840,"INTERNAL_WIDTH");
 req(cap.vals["ffn_geglu-47"].size()==(all.size()-1)*15360&&cap.vals["l_out-47"].size()==(all.size()-1)*3840&&cap.vals["ffn_out-47"].size()==(all.size()-1)*3840&&cap.vals["attn_out-47"].size()==(all.size()-1)*3840,"INTERNAL_ROWS");
 for(size_t j=t.size();j<all.size();j++){
 for(auto name:{"ffn_geglu-47","ffn_out-47","attn_out-47","l_out-47"}){auto width=cap.widths[name];auto *p=cap.vals[name].data()+(j-1)*width;for(int k=0;k<width;k++)req(std::isfinite(p[k]),"INTERNAL_FINITE");internal.write(reinterpret_cast<const char*>(p),width*sizeof(float));}
 auto *hv=llama_get_embeddings_ith(ctx,j-1);auto *z=llama_get_logits_ith(ctx,j-1);req(hv&&z,"HIDDEN_AND_LOGITS");
 for(int i=0;i<d;i++)req(std::isfinite(hv[i]),"FINITE_H");for(int i=0;i<nv;i++)req(std::isfinite(z[i]),"FINITE_Z");
 out.write(reinterpret_cast<const char*>(hv),d*sizeof(float));out.write(reinterpret_cast<const char*>(z),nv*sizeof(float));meta<<id<<'\t'<<j<<'\t'<<t.size()<<'\t'<<all.size()<<'\t'<<all[j]<<'\t'<<d<<'\t'<<nv<<'\n';++total;
 }++count;req(total<=192,"TARGET_BUDGET");
 }req(count==8&&bool(out)&&bool(meta)&&bool(tokens),"COUNT");req(bool(internal),"INTERNAL_WRITE");internal.close();out.close();meta.close();tokens.close();llama_free(ctx);llama_model_free(model);llama_backend_free();std::cout<<"CAPTURE_ROWS="<<count<<"\n";return 0;
 }catch(const std::exception &e){std::cerr<<"R54_G12_CAPTURE_ERROR "<<e.what()<<"\n";return 1;}}
